from django.shortcuts import render, redirect, get_object_or_404
import json

from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_POST
from .forms import EmployerSignUpForm, JobSeekerSignUpForm
from .models import CustomUser, JobSeeker, Employer
from apps.jobs.models import Application

@ensure_csrf_cookie
def login_view(request):
    if request.method == 'POST':
        username_or_email = request.POST.get('username_or_email')
        password = request.POST.get('password')
        user_type = request.POST.get('user_type', 'job_seeker')

        try:
            user = CustomUser.objects.get(
                Q(username=username_or_email) | Q(email=username_or_email)
            )
            if user_type == 'job_seeker' and not user.is_job_seeker:
                messages.error(request, "Please select the correct user type (Job Seeker).")
                return render(request, 'accounts/login.html')
            elif user_type == 'employer' and not user.is_employer:
                messages.error(request, "Please select the correct user type (Employer).")
                return render(request, 'accounts/login.html')

            user = authenticate(request, username=user.username, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f"Welcome back, {user.username}!")
                if user.is_employer:
                    return redirect('dashboard:employer_dashboard')
                return redirect('dashboard:jobseeker_dashboard')
            else:
                messages.error(request, "Invalid password.")
        except CustomUser.DoesNotExist:
            messages.error(request, "No account found with these credentials.")
    
    return render(request, 'accounts/login.html')

def logout_view(request):
    logout(request)
    return redirect('/')

@login_required
def profile_view(request):
    if request.user.is_employer:
        return redirect('dashboard:employer_dashboard')
    elif request.user.is_job_seeker:
        return redirect('dashboard:jobseeker_dashboard')
    return redirect('home')

def employer_signup(request):
    if request.method == 'POST':
        form = EmployerSignUpForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Welcome! Your employer account has been created.')
            return redirect('dashboard:employer_dashboard')
    else:
        form = EmployerSignUpForm()
    return render(request, 'accounts/signup_employer.html', {'form': form})

def jobseeker_signup(request):
    if request.method == 'POST':
        form = JobSeekerSignUpForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Welcome! Your job seeker account has been created.')
            return redirect('dashboard:jobseeker_dashboard')
    else:
        form = JobSeekerSignUpForm()
    return render(request, 'accounts/signup_jobseeker.html', {'form': form})

def signup_view(request):
    return render(request, 'accounts/signup_choice.html')

@login_required
def user_profile(request):
    if not request.user.is_job_seeker:
        messages.error(request, "Access denied. Job seeker account required.")
        return redirect('home')
    
    context = {
        'user': request.user,
        'jobseeker': request.user.jobseeker,
        'applications': Application.objects.filter(job_seeker=request.user.jobseeker)
    }
    return render(request, 'accounts/user_profile.html', context)

@login_required
def employer_profile(request):
    if not request.user.is_employer:
        messages.error(request, "Access denied. Employer account required.")
        return redirect('home')
    
    context = {
        'user': request.user,
        'employer': request.user.employer,
        'jobs': request.user.employer.jobs.all()
    }
    return render(request, 'accounts/employer_profile.html', context)


def _json_body(request):
    if request.content_type and 'application/json' in request.content_type:
        try:
            return json.loads(request.body.decode('utf-8') or '{}')
        except json.JSONDecodeError:
            return None
    return None


def _form_errors(form):
    errors = {}
    for field, field_errors in form.errors.items():
        errors[field] = [str(e) for e in field_errors]
    return errors


@csrf_exempt
@require_POST
def api_login(request):
    payload = _json_body(request)
    if payload is None:
        payload = request.POST

    username_or_email = payload.get('username_or_email')
    password = payload.get('password')
    user_type = payload.get('user_type', 'job_seeker')

    if not username_or_email or not password:
        return JsonResponse({'ok': False, 'errors': {'detail': ['username_or_email and password are required']}}, status=400)

    try:
        user = CustomUser.objects.get(Q(username=username_or_email) | Q(email=username_or_email))
    except CustomUser.DoesNotExist:
        return JsonResponse({'ok': False, 'errors': {'detail': ['No account found with these credentials']}}, status=400)

    if user_type == 'job_seeker' and not user.is_job_seeker:
        return JsonResponse({'ok': False, 'errors': {'user_type': ['Please select the correct user type (Job Seeker)']}}, status=400)
    if user_type == 'employer' and not user.is_employer:
        return JsonResponse({'ok': False, 'errors': {'user_type': ['Please select the correct user type (Employer)']}}, status=400)

    authed = authenticate(request, username=user.username, password=password)
    if authed is None:
        return JsonResponse({'ok': False, 'errors': {'detail': ['Invalid password']}}, status=400)

    login(request, authed)
    return JsonResponse({
        'ok': True,
        'user': {
            'id': authed.id,
            'username': authed.username,
            'email': authed.email,
            'is_employer': authed.is_employer,
            'is_job_seeker': authed.is_job_seeker,
        }
    })


@csrf_exempt
@require_POST
def api_signup_employer(request):
    payload = _json_body(request)
    if payload is None:
        payload = request.POST

    form = EmployerSignUpForm(payload, request.FILES)
    if not form.is_valid():
        return JsonResponse({'ok': False, 'errors': _form_errors(form)}, status=400)

    user = form.save()
    return JsonResponse({
        'ok': True,
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'is_employer': user.is_employer,
        },
        'employer': {
            'id': user.employer.id,
            'company_name': user.employer.company_name,
        }
    }, status=201)


@csrf_exempt
@require_POST
def api_signup_jobseeker(request):
    payload = _json_body(request)
    if payload is None:
        payload = request.POST

    form = JobSeekerSignUpForm(payload, request.FILES)
    if not form.is_valid():
        return JsonResponse({'ok': False, 'errors': _form_errors(form)}, status=400)

    user = form.save()
    return JsonResponse({
        'ok': True,
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'is_job_seeker': user.is_job_seeker,
        },
        'jobseeker': {
            'id': user.jobseeker.id,
            'skills': user.jobseeker.skills,
        }
    }, status=201)