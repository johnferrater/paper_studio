"""Authentication backend that accepts a username or an email address."""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class UsernameOrEmailBackend(ModelBackend):
    """Authenticate with either the username or the email address.

    The sign-in screen promises "Username or email", so the backend first
    looks for an account whose email matches, then falls back to the
    standard username lookup.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        UserModel = get_user_model()
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)

        if username and password:
            user = (
                UserModel._default_manager.filter(email__iexact=username)
                .order_by("id")
                .first()
            )
            if user and self.user_can_authenticate(user):
                if user.check_password(password):
                    return user

        return super().authenticate(request, username=username, password=password, **kwargs)
