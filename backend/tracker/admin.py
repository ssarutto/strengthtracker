from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Lift, Workout, ModelConfig, Job

admin.site.register(User, UserAdmin)
for model in [Lift, Workout, ModelConfig, Job]:
    admin.site.register(model)
