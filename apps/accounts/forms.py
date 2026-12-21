from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, UserChangeForm

from .models import RoisumUser


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = RoisumUser
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = RoisumUser.objects.normalize_email(self.cleaned_data['email'])
        if RoisumUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class EmailAuthenticationForm(AuthenticationForm):
    username = forms.EmailField(label="Email address", widget=forms.EmailInput(
        attrs={'autocomplete': 'email', 'autofocus': True}
    ))


class ProfileForm(forms.ModelForm):
    class Meta:
        model = RoisumUser
        fields = ('first_name', 'last_name', 'bio', 'phone_number', 'profile_pic')
        widgets = {'bio': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['profile_pic'].required = False


class CustomUserChangeForm(UserChangeForm):
    class Meta:
        model = RoisumUser
        fields = ("email",)
