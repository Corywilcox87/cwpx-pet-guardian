"""Integration constants."""
DOMAIN = "cwpx_pet_guardian"
PLATFORMS = ["sensor", "binary_sensor", "button"]
DEFAULTS = {
    "max_age": 120, "max_accuracy": 35, "near_m": 45, "far_m": 100,
    "departure_delay": 30, "return_delay": 60, "separation_delay": 120,
    "auto_live": True, "auto_light": False, "auto_walk": True,
    "wake_on_home_loss": False, "refresh_phone": False, "retention_days": 30,
}
