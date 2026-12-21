from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import render, redirect
from django.views.decorators.http import require_POST
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.accounts.forms import CustomUserCreationForm, EmailAuthenticationForm, ProfileForm
from apps.accounts.serializers import UserSerializer


login_view = LoginView.as_view(
    template_name='login.html',
    authentication_form=EmailAuthenticationForm,
    redirect_authenticated_user=True,
)


def register(request):
    if request.user.is_authenticated:
        return redirect('index')
    form = CustomUserCreationForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Account created. You can now sign in.")
        return redirect('login')
    return render(request, 'register.html', {'form': form})


@require_POST
def logout_view(request):
    logout(request)
    return redirect('index')


@login_required
def profile(request):
    form = ProfileForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
        instance=request.user,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Your profile has been updated.")
        return redirect('profile')
    return render(request, 'profile.html', {'form': form})


class UserProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user
