from industries.ecommerce import EcommerceIndustryProfile
from industries.ride_hailing import RideHailingIndustryProfile
from industries.subscription import SubscriptionIndustryProfile
from industries.telco import TelcoIndustryProfile

INDUSTRY_REGISTRY = {
    'telco': TelcoIndustryProfile(),
    'ride_hailing': RideHailingIndustryProfile(),
    'ecommerce': EcommerceIndustryProfile(),
    'subscription': SubscriptionIndustryProfile(),
}


def get_industry_profile(industry_id='telco'):
    """Return the registered industry profile for industry_id."""
    profile = INDUSTRY_REGISTRY.get(industry_id)
    if profile is None:
        raise ValueError(f"Unsupported industry: '{industry_id}'. Available: {list(INDUSTRY_REGISTRY.keys())}")
    return profile


def list_industries():
    """List all registered industry IDs and display names."""
    return [
        {'industry_id': key, 'display_name': profile.display_name}
        for key, profile in INDUSTRY_REGISTRY.items()
    ]
