from django.contrib import admin
from .models import (
    AstroEvent,
    DashaPeriod,
    DataSource,
    Instrument,
    InvestmentRecommendation,
    MarketPrice,
    ModelExperiment,
    ModelMetric,
    NatalChart,
    PlanetaryAspect,
    PlanetaryPosition,
    Prediction,
    StatisticalTest,
    TechnicalIndicator,
)

for model in (
    Instrument,
    DataSource,
    MarketPrice,
    TechnicalIndicator,
    NatalChart,
    PlanetaryPosition,
    PlanetaryAspect,
    DashaPeriod,
    AstroEvent,
    ModelExperiment,
    ModelMetric,
    Prediction,
    StatisticalTest,
    InvestmentRecommendation,
):
    admin.site.register(model)
