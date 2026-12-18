from django.contrib import admin
from .models import BirthDetail, Consent, Investor, InvestorPerformance, SurveyResponse

admin.site.register(Investor)
admin.site.register(Consent)
admin.site.register(BirthDetail)
admin.site.register(SurveyResponse)
admin.site.register(InvestorPerformance)
