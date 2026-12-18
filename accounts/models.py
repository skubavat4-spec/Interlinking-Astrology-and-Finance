from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models


class AppUserManager(BaseUserManager):
    """Manager for the custom app_users authentication model."""

    def create_user(self, username, email, password=None, role='user', investor=None, **extra_fields):
        if not username:
            raise ValueError('Username is required.')
        if not email:
            raise ValueError('Email is required.')
        email = self.normalize_email(email)
        user = self.model(
            username=username,
            email=email,
            role=role,
            investor=investor,
            **extra_fields,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault('is_active', True)
        return self.create_user(username=username, email=email, password=password, role='admin', **extra_fields)


class AppUser(AbstractBaseUser):
    """Table 19: app_users — Login & Role Management."""

    ROLE_CHOICES = [
        ('user', 'Investor'),
        ('admin', 'Admin / Researcher'),
    ]

    user_id = models.AutoField(primary_key=True)
    username = models.CharField(max_length=50, unique=True)
    email = models.EmailField(max_length=100, unique=True)
    password = models.TextField(db_column='password_hash')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='user')
    investor = models.ForeignKey(
        'investors.Investor',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        db_column='investor_id',
        related_name='app_users',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login = models.DateTimeField(null=True, blank=True)

    objects = AppUserManager()

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['email']

    class Meta:
        db_table = 'app_users'
        verbose_name = 'App User'
        verbose_name_plural = 'App Users'

    def __str__(self):
        return f'{self.username} ({self.role})'

    @property
    def is_staff(self):
        return self.role == 'admin'

    @property
    def is_superuser(self):
        return self.role == 'admin'

    def has_perm(self, perm, obj=None):
        return self.role == 'admin'

    def has_module_perms(self, app_label):
        return self.role == 'admin'
