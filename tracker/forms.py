from zoneinfo import available_timezones

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Activity, MonthlyReflection, UserProfile
from .services.dates import month_bounds


class EmailLoginForm(AuthenticationForm):
    username = forms.CharField(label="Email or username", max_length=254,
                               widget=forms.TextInput(attrs={"autocomplete": "username"}))

    def clean(self):
        identifier = self.cleaned_data.get("username", "")
        if "@" in identifier:
            matches = User.objects.filter(email__iexact=identifier)
            if matches.count() == 1:
                self.cleaned_data["username"] = matches.get().username
            elif matches.exists():
                raise forms.ValidationError("Please sign in with your username.")
        return super().clean()


class AccountEmailForm(forms.ModelForm):
    email = forms.EmailField(max_length=254)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This email is already in use.")
        return email

    class Meta:
        model = User
        fields = ["email"]


class RegisterForm(UserCreationForm, AccountEmailForm):
    use_examples = forms.BooleanField(
        label="Start with the 7 example activities", required=False, initial=True
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ["username", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].help_text = ""
        self.fields["password1"].help_text = "Select a strong password."
        self.fields["password2"].help_text = ""

    def validate_password_for_user(self, user, password_field_name="password1"):
        password = self.cleaned_data.get(password_field_name)
        if password:
            try:
                password_validation.validate_password(password, user)
            except forms.ValidationError as error:
                self.fields[password_field_name].help_text = ""
                self.add_error(password_field_name, error.messages[0])


class ActivityForm(forms.ModelForm):
    target_days = forms.IntegerField(
        label="Monthly target (days)", min_value=1, max_value=31
    )
    start_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    class Meta:
        model = Activity
        fields = ["name", "description", "category", "colour"]
        widgets = {"colour": forms.TextInput(attrs={"type": "color"})}

    def __init__(self, *args, year, month, **kwargs):
        super().__init__(*args, **kwargs)
        self.first, self.last = month_bounds(year, month)
        self.fields["start_date"].widget.attrs.update(
            min=self.first.isoformat(), max=self.last.isoformat()
        )

    def clean_start_date(self):
        value = self.cleaned_data["start_date"]
        if not self.first <= value <= self.last:
            raise forms.ValidationError("Pick a date inside the selected month.")
        return value

    def clean(self):
        cleaned = super().clean()
        start, target = cleaned.get("start_date"), cleaned.get("target_days")
        if start and target and target > (self.last - start).days + 1:
            self.add_error("target_days", "The target is more days than remain "
                           f"from the start date ({(self.last - start).days + 1}).")
        return cleaned


class ProfileForm(AccountEmailForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]


class PreferencesForm(forms.ModelForm):
    timezone = forms.ChoiceField(label="Time zone")

    class Meta:
        model = UserProfile
        fields = [
            "theme", "timezone", "activity_limit", "auto_carry_forward",
            "grade_outstanding", "grade_excellent", "grade_good",
            "grade_average", "grade_needs_improvement",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["timezone"].choices = [
            (z, z) for z in sorted(available_timezones())
        ]

    def clean(self):
        cleaned = super().clean()
        grades = [cleaned.get(name) for name in self.Meta.fields[4:]]
        if None not in grades and not (
            100 >= grades[0] > grades[1] > grades[2] > grades[3] > grades[4] > 0
        ):
            raise forms.ValidationError(
                "Grade thresholds must go from high to low, between 1 and 100."
            )
        return cleaned


class ReflectionForm(forms.ModelForm):
    class Meta:
        model = MonthlyReflection
        fields = ["notes"]
        widgets = {"notes": forms.Textarea(attrs={
            "rows": 6, "placeholder": "What went well? What will you change?"
        })}


class WeeklyTaskForm(forms.Form):
    name = forms.CharField(max_length=100)
