"""Jalid ColdChain — cold-chain dispatch planning for fragile health networks.

Original JALID algorithm by Sharif Ahmed Mohammed Musaed AL-MAHMODI.
AI-assisted implementation; see README for disclosure and evidence limits.
"""
from .domain import Facility, Lot, Plan, Route, Stop, Vehicle
from .jalid import JalidConfig, plan_jalid
from .thermal import degree_hours, mean_kinetic_temperature

__version__ = "0.4.0"
__all__ = ["Facility", "Lot", "Plan", "Route", "Stop", "Vehicle",
           "JalidConfig", "plan_jalid", "degree_hours",
           "mean_kinetic_temperature", "__version__"]
