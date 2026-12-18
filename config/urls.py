from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path


def root_redirect(request):
    if request.user.is_authenticated:
        if request.user.role == 'admin' and not getattr(request.user, 'investor_id', None):
            return redirect('research_overview')
        return redirect('investor_home')
    if request.COOKIES.get('astro_registered') == '1':
        return redirect('login')
    return redirect('register')


urlpatterns = [
    path('', root_redirect, name='root'),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('dashboard/', include('investors.urls')),
    path('research/', include('research.urls')),
]
