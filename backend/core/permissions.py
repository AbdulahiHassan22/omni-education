from rest_framework.permissions import BasePermission

from .models import User


class HasSystemRole(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in self.allowed_roles
        )


class IsPlatformAdmin(HasSystemRole):
    allowed_roles = (User.PLATFORM_ADMIN,)


class IsInstitutionAdmin(HasSystemRole):
    allowed_roles = (User.INSTITUTION_ADMIN,)
