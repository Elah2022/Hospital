# User admin has been moved to /admin/settings/users/
# The Django admin User model is no longer registered here

from django.contrib import admin
from django.contrib.auth.models import Group

# Unregister Group model from Django admin
try:
    admin.site.unregister(Group)
except admin.sites.NotRegistered:
    pass
