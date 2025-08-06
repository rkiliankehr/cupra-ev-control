#!/usr/bin/env python3
"""
Cupra WeConnect CLI - Consolidated vehicle control and monitoring tool

This tool provides a unified interface for monitoring and controlling your Cupra Born
through the WeConnect API. It supports reading vehicle status, controlling charging,
managing climate control, and basic lock operations.

Usage:
    cupractl [global-options] <subcommand> [subcommand-options]
    
Configuration:
    Create a cupra-config.yaml file to store credentials and defaults.
"""

import argparse
import logging
import json
import sys
import os
import getpass
from datetime import datetime
from typing import Any, Dict, Optional, Tuple
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Warning: PyYAML not installed. Config file support disabled.")
    print("Install with: pip install pyyaml")
    yaml = None

try:
    from weconnect_cupra import weconnect
    from weconnect_cupra.service import Service
    from weconnect_cupra.elements.control_operation import ControlOperation
except ImportError:
    print("Error: WeConnect-Cupra library not found.")
    print("Please install it with: pip install weconnect-cupra-daern")
    sys.exit(1)


class CupraConfig:
    """Configuration management for Cupra CLI."""
    
    def __init__(self, config_path: Optional[str] = None):
        """Initialize configuration."""
        self.config = {}
        self.config_path = config_path or "cupra-config.yaml"
        self.load_config()
    
    def load_config(self) -> None:
        """Load configuration from YAML file."""
        if not yaml:
            return
        
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    self.config = yaml.safe_load(f) or {}
                print(f"✅ Loaded config from: {self.config_path}")
            except Exception as e:
                print(f"⚠️  Error loading config: {e}")
    
    def get(self, path: str, default: Any = None) -> Any:
        """Get configuration value by path (e.g., 'credentials.username')."""
        keys = path.split('.')
        value = self.config
        for key in keys:
            if isinstance(value, dict) and key in value:
                value = value[key]
            else:
                return default
        return value
    
    def create_example_config(self) -> None:
        """Create an example configuration file."""
        example_config = {
            'credentials': {
                'username': 'your.email@example.com',
                'password': 'your_password  # Optional - will prompt if not provided'
            },
            'vehicle': {
                'vin': 'YOUR_VIN_HERE  # Optional - uses first vehicle if not specified',
                'nickname': 'My Cupra Born  # Optional - for display purposes'
            },
            'connection': {
                'service': 'MY_CUPRA  # MY_CUPRA, WE_CONNECT, or WE_CHARGE',
                'timeout': 30,
                'retry_attempts': 3
            },
            'defaults': {
                'charge': {
                    'target_soc': 80,
                    'max_current': 16
                },
                'climate': {
                    'temperature': 21,
                    'duration': 30
                },
                'output': {
                    'format': 'text  # text or json',
                    'save_path': './cupra_data'
                }
            }
        }
        
        if yaml:
            with open('cupra-config-example.yaml', 'w') as f:
                yaml.dump(example_config, f, default_flow_style=False, sort_keys=False)
            print(f"📝 Created example config file: cupra-config-example.yaml")
            print(f"   Copy to {self.config_path} and update with your credentials.")
        else:
            print("❌ PyYAML not installed. Cannot create config file.")


class CupraAPI:
    """Core API interaction class for Cupra vehicles."""
    
    def __init__(self, username: str, password: str, vin: Optional[str] = None, 
                 service: str = 'MY_CUPRA', debug: bool = False):
        """Initialize the API connection."""
        self.username = username
        self.password = password
        self.target_vin = vin
        self.service = service
        self.debug = debug
        self.weconnect = None
        self.vehicle = None
        
        if debug:
            logging.basicConfig(level=logging.DEBUG)
        else:
            logging.basicConfig(level=logging.INFO)
    
    def connect(self) -> bool:
        """Connect to WeConnect service and select vehicle."""
        try:
            print("🔌 Connecting to Cupra WeConnect service...")
            
            service_enum = getattr(Service, self.service)
            self.weconnect = weconnect.WeConnect(
                username=self.username,
                password=self.password,
                updateAfterLogin=False,
                loginOnInit=False,
                service=service_enum
            )
            
            print("🔐 Authenticating...")
            self.weconnect.login()
            
            print("📡 Updating vehicle data...")
            self.weconnect.update()
            
            # Select vehicle
            if not self.weconnect.vehicles:
                print("❌ No vehicles found in account")
                return False
            
            if self.target_vin:
                if self.target_vin in self.weconnect.vehicles:
                    self.vehicle = self.weconnect.vehicles[self.target_vin]
                    print(f"🚗 Selected vehicle: {self.target_vin}")
                else:
                    print(f"❌ Vehicle {self.target_vin} not found")
                    available_vins = list(self.weconnect.vehicles.keys())
                    print(f"   Available VINs: {', '.join(available_vins)}")
                    return False
            else:
                # Use first vehicle if no VIN specified
                vin, vehicle = next(iter(self.weconnect.vehicles.items()))
                self.vehicle = vehicle
                self.target_vin = vin
                print(f"🚗 Using first vehicle: {vin}")
            
            return True
            
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            return False
    
    def extract_value(self, obj) -> Any:
        """Extract actual values from WeConnect objects."""
        if obj is None:
            return None
        
        # Handle primitive types
        if isinstance(obj, (str, int, float, bool)):
            return obj
        
        # Handle datetime objects
        if hasattr(obj, 'isoformat'):
            try:
                return obj.isoformat()
            except:
                return str(obj)
        
        # Handle WeConnect objects with 'value' property
        if hasattr(obj, 'value'):
            try:
                return self.extract_value(obj.value)
            except:
                pass
        
        # Handle lists
        if isinstance(obj, (list, tuple)):
            return [self.extract_value(item) for item in obj]
        
        # Handle dictionaries
        if isinstance(obj, dict):
            return {key: self.extract_value(value) for key, value in obj.items()}
        
        # For objects, try to get meaningful string representation
        return str(obj)
    
    def get_vehicle_status(self, domains: Optional[list] = None) -> Dict[str, Any]:
        """Get comprehensive vehicle status data."""
        if not self.vehicle:
            raise RuntimeError("Not connected to vehicle")
        
        status_data = {
            "vin": self.target_vin,
            "nickname": getattr(self.vehicle, 'nickname', None),
            "timestamp": datetime.now().isoformat(),
            "domains": {}
        }
        
        # Discover all available domains dynamically
        available_domains = []
        if hasattr(self.vehicle, 'domains'):
            available_domains = list(self.vehicle.domains.keys())
            print(f"🔍 Discovered domains: {', '.join(available_domains)}")
        
        # Filter domains if specified
        if domains:
            available_domains = [d for d in available_domains if d in domains]
        
        # Extract data from each domain
        if hasattr(self.vehicle, 'domains'):
            for domain_name in available_domains:
                if domain_name in self.vehicle.domains:
                    domain_data = self._extract_domain_data(domain_name, self.vehicle.domains[domain_name])
                    if domain_data:
                        status_data["domains"][domain_name] = domain_data
        
        return status_data
    
    def _extract_domain_data(self, domain_name: str, domain) -> Optional[Dict[str, Any]]:
        """Extract data from a specific domain."""
        domain_data = {}
        
        if domain_name == "charging":
            # Battery Status
            if "batteryStatus" in domain:
                battery = domain["batteryStatus"]
                battery_data = {}
                for attr in ['currentSOC_pct', 'cruisingRangeElectric_km', 'chargingState']:
                    if hasattr(battery, attr):
                        try:
                            value = getattr(battery, attr)
                            if value is not None:
                                battery_data[attr] = self.extract_value(value)
                        except:
                            pass
                if battery_data:
                    domain_data['batteryStatus'] = battery_data
            
            # Charging Status
            if "chargingStatus" in domain:
                charging_status = domain["chargingStatus"]
                status_data = {}
                # Only extract fields that actually exist in chargingStatus
                for attr in ['chargingState', 'carCapturedTimestamp']:
                    if hasattr(charging_status, attr):
                        try:
                            value = getattr(charging_status, attr)
                            if value is not None:
                                status_data[attr] = self.extract_value(value)
                        except:
                            pass
                if status_data:
                    domain_data['chargingStatus'] = status_data
            
            # Extract plug status from plugStatus subdomain
            if "plugStatus" in domain:
                plug_status = domain["plugStatus"]
                plug_data = {}
                # Extract all available attributes from plugStatus
                for attr in ['plugConnectionState', 'plugLockState', 'externalPower', 'ledColor', 'carCapturedTimestamp']:
                    if hasattr(plug_status, attr):
                        try:
                            value = getattr(plug_status, attr)
                            if value is not None:
                                plug_data[attr] = self.extract_value(value)
                        except:
                            pass
                if plug_data:
                    domain_data['plugStatus'] = plug_data
            
            # Charging Settings
            if "chargingSettings" in domain:
                charging_settings = domain["chargingSettings"]
                settings_data = {}
                for attr in ['targetSOC_pct', 'maxChargeCurrentAC']:
                    if hasattr(charging_settings, attr):
                        try:
                            value = getattr(charging_settings, attr)
                            if value is not None:
                                settings_data[attr] = self.extract_value(value)
                        except:
                            pass
                if settings_data:
                    domain_data['chargingSettings'] = settings_data
        
        elif domain_name == "access":
            if "accessStatus" in domain:
                access_status = domain["accessStatus"]
                status_data = {}
                for attr in ['doors', 'windows', 'overallStatus', 'doorLockStatus', 'carCapturedTimestamp']:
                    if hasattr(access_status, attr):
                        try:
                            value = getattr(access_status, attr)
                            if value is not None:
                                status_data[attr] = self.extract_value(value)
                        except:
                            pass
                if status_data:
                    domain_data['accessStatus'] = status_data
        
        elif domain_name == "climatisation":
            if "climatisationStatus" in domain:
                climate_status = domain["climatisationStatus"]
                climate_data = {}
                for attr in ['climatisationState', 'targetTemperature', 'carCapturedTimestamp']:
                    if hasattr(climate_status, attr):
                        try:
                            value = getattr(climate_status, attr)
                            if value is not None:
                                climate_data[attr] = self.extract_value(value)
                        except:
                            pass
                if climate_data:
                    domain_data['climatisationStatus'] = climate_data
            
            # Extract climatisation settings
            if "climatisationSettings" in domain:
                climate_settings = domain["climatisationSettings"]
                settings_data = {}
                for attr in ['targetTemperature_C', 'targetTemperature_F', 'temperatureUnit', 'carCapturedTimestamp']:
                    if hasattr(climate_settings, attr):
                        try:
                            value = getattr(climate_settings, attr)
                            if value is not None:
                                settings_data[attr] = self.extract_value(value)
                        except:
                            pass
                if settings_data:
                    domain_data['climatisationSettings'] = settings_data
        
        elif domain_name == "parking":
            if "parkingPosition" in domain:
                parking_position = domain["parkingPosition"]
                position_data = {}
                for attr in ['latitude', 'longitude', 'carCapturedTimestamp']:
                    if hasattr(parking_position, attr):
                        try:
                            value = getattr(parking_position, attr)
                            if value is not None:
                                position_data[attr] = self.extract_value(value)
                        except:
                            pass
                if position_data:
                    domain_data['parkingPosition'] = position_data
        
        elif domain_name == "status":
            if "connectionStatus" in domain:
                connection_status = domain["connectionStatus"]
                conn_data = {}
                status_attributes = ['isOnline', 'carCapturedTimestamp', 'lastUpdateFromCar', 
                                   'lastUpdateFromServer', 'connectionState', 'online']
                for attr in status_attributes:
                    if hasattr(connection_status, attr):
                        try:
                            value = getattr(connection_status, attr)
                            if value is not None and str(value) != "None":
                                conn_data[attr] = self.extract_value(value)
                        except:
                            pass
                if conn_data:
                    domain_data['connectionStatus'] = conn_data
        
        elif domain_name == "measurements":
            # Extract mileage/odometer, fuel level, range data
            if "odometerStatus" in domain:
                odometer_status = domain["odometerStatus"]
                odometer_data = {}
                for attr in ['odometer', 'carCapturedTimestamp']:
                    if hasattr(odometer_status, attr):
                        try:
                            value = getattr(odometer_status, attr)
                            if value is not None:
                                odometer_data[attr] = self.extract_value(value)
                        except:
                            pass
                if odometer_data:
                    domain_data['odometerStatus'] = odometer_data
            
            if "rangeStatus" in domain:
                range_status = domain["rangeStatus"]
                range_data = {}
                for attr in ['totalRange_km', 'electricRange_km', 'carCapturedTimestamp']:
                    if hasattr(range_status, attr):
                        try:
                            value = getattr(range_status, attr)
                            if value is not None:
                                range_data[attr] = self.extract_value(value)
                        except:
                            pass
                if range_data:
                    domain_data['rangeStatus'] = range_data
            
            if "fuelLevelStatus" in domain:
                fuel_level = domain["fuelLevelStatus"]
                fuel_data = {}
                for attr in ['currentFuelLevel_pct', 'carCapturedTimestamp']:
                    if hasattr(fuel_level, attr):
                        try:
                            value = getattr(fuel_level, attr)
                            if value is not None:
                                fuel_data[attr] = self.extract_value(value)
                        except:
                            pass
                if fuel_data:
                    domain_data['fuelLevelStatus'] = fuel_data
        
        elif domain_name == "readiness":
            if "readinessStatus" in domain:
                readiness_status = domain["readinessStatus"]
                readiness_data = {}
                readiness_attributes = ['connectionState', 'batteryPowerLevel', 'carCapturedTimestamp']
                for attr in readiness_attributes:
                    if hasattr(readiness_status, attr):
                        try:
                            value = getattr(readiness_status, attr)
                            if value is not None:
                                readiness_data[attr] = self.extract_value(value)
                        except:
                            pass
                if readiness_data:
                    domain_data['readinessStatus'] = readiness_data
        
        elif domain_name == "maintenance":
            if "maintenanceStatus" in domain:
                maintenance_status = domain["maintenanceStatus"]
                maintenance_data = {}
                maintenance_attributes = ['mileage_km', 'inspectionDue_days', 'inspectionDue_km', 
                                        'oilServiceDue_days', 'oilServiceDue_km', 'carCapturedTimestamp']
                for attr in maintenance_attributes:
                    if hasattr(maintenance_status, attr):
                        try:
                            value = getattr(maintenance_status, attr)
                            if value is not None:
                                maintenance_data[attr] = self.extract_value(value)
                        except:
                            pass
                if maintenance_data:
                    domain_data['maintenanceStatus'] = maintenance_data
        
        elif domain_name == "fuelStatus":
            if "rangeStatus" in domain:
                range_status = domain["rangeStatus"]
                fuel_range_data = {}
                for attr in ['primaryEngine', 'secondaryEngine', 'carCapturedTimestamp']:
                    if hasattr(range_status, attr):
                        try:
                            value = getattr(range_status, attr)
                            if value is not None:
                                fuel_range_data[attr] = self.extract_value(value)
                        except:
                            pass
                if fuel_range_data:
                    domain_data['rangeStatus'] = fuel_range_data
        
        else:
            # Generic domain handler for unknown domains
            # Extract all available sub-components
            for sub_name in dir(domain):
                if not sub_name.startswith('_') and sub_name not in ['enabled', 'carCapturedTimestamp']:
                    try:
                        sub_component = getattr(domain, sub_name)
                        if sub_component is not None and hasattr(sub_component, '__dict__'):
                            sub_data = {}
                            # Extract all attributes from the sub-component
                            for attr_name in dir(sub_component):
                                if not attr_name.startswith('_') and not callable(getattr(sub_component, attr_name, None)):
                                    try:
                                        attr_value = getattr(sub_component, attr_name)
                                        if attr_value is not None:
                                            sub_data[attr_name] = self.extract_value(attr_value)
                                    except:
                                        pass
                            if sub_data:
                                domain_data[sub_name] = sub_data
                        elif sub_component is not None:
                            domain_data[sub_name] = self.extract_value(sub_component)
                    except:
                        pass
        
        return domain_data if domain_data else None
    
    def control_charging(self, action: str) -> Tuple[bool, str]:
        """Control charging (start/stop)."""
        if not self.vehicle:
            return False, "Not connected to vehicle"
        
        try:
            if not (hasattr(self.vehicle, 'controls') and 
                   hasattr(self.vehicle.controls, 'chargingControl') and
                   self.vehicle.controls.chargingControl is not None):
                return False, "Charging control not available"
            
            charging_control = self.vehicle.controls.chargingControl
            if not getattr(charging_control, 'enabled', False):
                return False, "Charging control not enabled"
            
            if action.lower() == 'start':
                charging_control.value = ControlOperation.START
            elif action.lower() == 'stop':
                charging_control.value = ControlOperation.STOP
            else:
                return False, f"Invalid action: {action}"
            
            return True, f"Charging {action} command sent successfully"
            
        except Exception as e:
            return False, f"Failed to {action} charging: {e}"
    
    def control_climatisation(self, action: str) -> Tuple[bool, str]:
        """Control climatisation (start/stop)."""
        if not self.vehicle:
            return False, "Not connected to vehicle"
        
        try:
            if not (hasattr(self.vehicle, 'controls') and 
                   hasattr(self.vehicle.controls, 'climatizationControl') and
                   self.vehicle.controls.climatizationControl is not None):
                return False, "Climatisation control not available"
            
            climate_control = self.vehicle.controls.climatizationControl
            if not getattr(climate_control, 'enabled', False):
                return False, "Climatisation control not enabled"
            
            if action.lower() == 'start':
                climate_control.value = ControlOperation.START
            elif action.lower() == 'stop':
                climate_control.value = ControlOperation.STOP
            else:
                return False, f"Invalid action: {action}"
            
            return True, f"Climatisation {action} command sent successfully"
            
        except Exception as e:
            return False, f"Failed to {action} climatisation: {e}"
    
    def get_soc_capabilities(self) -> Tuple[int, int, int]:
        """Get SOC capabilities (min, max, step) if available."""
        try:
            if "charging" in self.vehicle.domains:
                charging_settings = self.vehicle.domains["charging"]["chargingSettings"]
                if hasattr(charging_settings, 'targetSOC_pct'):
                    target_soc_obj = charging_settings.targetSOC_pct
                    
                    # Try to find min/max/step attributes
                    min_val = getattr(target_soc_obj, 'min', 10)
                    max_val = getattr(target_soc_obj, 'max', 100)
                    step = getattr(target_soc_obj, 'step', 10)
                    
                    return min_val, max_val, step
        except:
            pass
        
        # Return defaults if we can't determine
        return 10, 100, 10
    
    def set_charge_target_soc(self, target_soc: int) -> Tuple[bool, str]:
        """Set target state of charge percentage."""
        if not self.vehicle:
            return False, "Not connected to vehicle"
        
        # Valid SOC values: 50-100% in 10% increments (confirmed by testing)
        valid_soc_values = [50, 60, 70, 80, 90, 100]
        
        if target_soc not in valid_soc_values:
            closest = min(valid_soc_values, key=lambda x: abs(x - target_soc))
            return False, f"Invalid target SOC {target_soc}%. Valid values are: {', '.join(map(str, valid_soc_values))}%. Closest valid value: {closest}%"
        
        try:
            if "charging" not in self.vehicle.domains:
                return False, "Charging domain not available"
            
            charging_settings = self.vehicle.domains["charging"]["chargingSettings"]
            
            if not (hasattr(charging_settings, 'targetSOC_pct') and
                   getattr(charging_settings.targetSOC_pct, 'enabled', False)):
                return False, "Target SOC setting not available or not enabled"
            
            # Get current value for reference
            current_soc = getattr(charging_settings.targetSOC_pct, 'value', None)
            
            # Try to set the value
            charging_settings.targetSOC_pct.value = float(target_soc)
            return True, f"Target SOC set to {target_soc}% (was {current_soc}%)"
            
        except Exception as e:
            return False, f"Failed to set target SOC: {e}"
    
    def set_charge_max_current(self, current: int) -> Tuple[bool, str]:
        """Set maximum AC charging current."""
        if not self.vehicle:
            return False, "Not connected to vehicle"
        
        valid_currents = [6, 10, 13, 16, 20, 25, 32]
        if current not in valid_currents:
            return False, f"Invalid current. Valid values: {valid_currents}"
        
        try:
            if "charging" not in self.vehicle.domains:
                return False, "Charging domain not available"
            
            charging_settings = self.vehicle.domains["charging"]["chargingSettings"]
            
            if not (hasattr(charging_settings, 'maxChargeCurrentAC') and
                   getattr(charging_settings.maxChargeCurrentAC, 'enabled', False)):
                return False, "Max charge current setting not available or not enabled"
            
            charging_settings.maxChargeCurrentAC.value = current
            return True, f"Max charge current set to {current}A"
            
        except Exception as e:
            return False, f"Failed to set max charge current: {e}"


class CupraCLI:
    """Main CLI application for Cupra control."""
    
    def __init__(self):
        """Initialize CLI application."""
        self.config = None
        self.api = None
    
    def create_parser(self) -> argparse.ArgumentParser:
        """Create the argument parser with subcommands."""
        parser = argparse.ArgumentParser(
            prog='cupractl',
            description='Cupra WeConnect CLI - Control and monitor your Cupra Born',
            epilog='Use "cupractl <subcommand> --help" for subcommand-specific help'
        )
        
        # Global arguments
        parser.add_argument('-u', '--username', 
                           help='WeConnect username (or from config)')
        parser.add_argument('-p', '--password', 
                           help='WeConnect password (or from config)')
        parser.add_argument('--config', 
                           help='Path to config file (default: cupra-config.yaml)')
        parser.add_argument('--vin', 
                           help='Target specific vehicle by VIN')
        parser.add_argument('--service', 
                           choices=['MY_CUPRA', 'WE_CONNECT', 'WE_CHARGE'],
                           default='MY_CUPRA',
                           help='WeConnect service type')
        parser.add_argument('--debug', 
                           action='store_true',
                           help='Enable debug logging')
        parser.add_argument('--create-config', 
                           action='store_true',
                           help='Create example config file')
        
        # Subcommands
        subparsers = parser.add_subparsers(dest='subcommand', help='Available subcommands')
        
        # Status subcommand
        status_parser = subparsers.add_parser('status', 
                                            help='Get vehicle status',
                                            epilog='Note: Global options (--vin, --debug, etc.) must be placed before the subcommand.\nExample: cupractl --vin YOUR_VIN_HERE status --brief')
        status_parser.add_argument('--save-json', 
                                 nargs='?', 
                                 const='auto',
                                 help='Save data to JSON file')
        status_parser.add_argument('--domains', 
                                 help='Filter domains (comma-separated)')
        status_parser.add_argument('--brief', 
                                 action='store_true',
                                 help='Show brief summary only')
        
        # Charge subcommand
        charge_parser = subparsers.add_parser('charge', 
                                            help='Control charging',
                                            epilog='Examples:\n'
                                                   '  cupractl charge start --target-soc 80    # Start session with target\n'
                                                   '  cupractl charge set --target-soc 90      # Update active session or prepare\n'
                                                   '  cupractl charge stop                      # End charging session\n'
                                                   '  cupractl charge status                    # Show charging status\n'
                                                   '\n'
                                                   'Note: Global options (--vin, --debug, etc.) must be placed before the subcommand.\n'
                                                   'Example: cupractl --vin YOUR_VIN_HERE charge start --target-soc 80',
                                            formatter_class=argparse.RawDescriptionHelpFormatter)
        charge_parser.add_argument('action', 
                                 choices=['start', 'stop', 'status', 'set'],
                                 help='Charging action: start=begin session, stop=end session, status=show status, set=update active session or prepare settings')
        charge_parser.add_argument('--target-soc', 
                                 type=int,
                                 help='Set target SOC percentage (works with start/stop/set) - valid: 50,60,70,80,90,100')
        charge_parser.add_argument('--max-current', 
                                 type=int,
                                 help='Set max AC current (works with start/stop/set) - valid: 6,10,13,16,20,25,32')
        
        # Climate subcommand
        climate_parser = subparsers.add_parser('climate', 
                                             help='Control climatisation',
                                             epilog='Note: Global options (--vin, --debug, etc.) must be placed before the subcommand.\nExample: cupractl --vin YOUR_VIN_HERE climate start')
        climate_parser.add_argument('action', 
                                  choices=['start', 'stop', 'status'],
                                  help='Climate action')
        climate_parser.add_argument('--temperature', 
                                  type=float,
                                  help='Set target temperature (16-30°C) - if supported')
        
        # Lock subcommand
        lock_parser = subparsers.add_parser('lock', 
                                          help='Check lock/access status',
                                          epilog='Note: Global options (--vin, --debug, etc.) must be placed before the subcommand.\nExample: cupractl --vin YOUR_VIN_HERE lock status')
        lock_parser.add_argument('action', 
                               choices=['status'],
                               help='Lock action (currently status only)')
        
        # Discover subcommand
        discover_parser = subparsers.add_parser('discover',
                                              help='Discover all available vehicle domains and data',
                                              epilog='Note: Global options (--vin, --debug, etc.) must be placed before the subcommand.\nExample: cupractl --vin YOUR_VIN_HERE discover --save-json')
        discover_parser.add_argument('--save-json', 
                                   nargs='?', 
                                   const='auto',
                                   help='Save discovery data to JSON file')
        
        return parser
    
    def get_credentials(self, args) -> Tuple[Optional[str], Optional[str]]:
        """Get credentials from args, config, or prompt."""
        username = args.username
        password = args.password
        
        # Try to get from config if not provided
        if not username and self.config:
            username = self.config.get('credentials.username')
        
        if not password and self.config:
            password = self.config.get('credentials.password')
        
        # Prompt if still missing
        if not username:
            username = input("WeConnect username: ")
        
        if not password:
            password = getpass.getpass("WeConnect password: ")
        
        return username, password
    
    def print_status(self, status_data: Dict[str, Any], brief: bool = False) -> None:
        """Print status in formatted output."""
        print("\n" + "="*60)
        print("🚗 CUPRA VEHICLE STATUS")
        print("="*60)
        print(f"📅 Generated: {status_data['timestamp']}")
        print(f"🔍 VIN: {status_data['vin']}")
        print(f"   Nickname: {status_data.get('nickname', 'N/A')}")
        
        domains = status_data.get('domains', {})
        
        if brief:
            # Brief summary
            if 'charging' in domains:
                battery = domains['charging'].get('batteryStatus', {})
                print(f"\n🔋 Battery: {battery.get('currentSOC_pct', 'N/A')}%")
                print(f"   Range: {battery.get('cruisingRangeElectric_km', 'N/A')} km")
                print(f"   State: {battery.get('chargingState', 'N/A')}")
            
            if 'access' in domains:
                access = domains['access'].get('accessStatus', {})
                print(f"\n🔒 Security: {access.get('overallStatus', 'N/A')}")
                print(f"   Doors: {access.get('doorLockStatus', 'N/A')}")
            
            if 'climatisation' in domains:
                climate = domains['climatisation'].get('climatisationStatus', {})
                print(f"\n🌡️  Climate: {climate.get('climatisationState', 'N/A')}")
        else:
            # Full details
            if domains:
                print(f"\n📋 Available Domains ({len(domains)}):")
                
                for domain_name, domain_data in domains.items():
                    print(f"\n📦 {domain_name.upper()}")
                    print("-" * 40)
                    self._print_domain_data(domain_data, indent="   ")
            else:
                print("\n⚠️  No domain data available")
    
    def _print_domain_data(self, data: Any, indent: str = "") -> None:
        """Recursively print domain data."""
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, dict) and value:
                    print(f"{indent}📁 {key}:")
                    self._print_domain_data(value, indent + "   ")
                elif isinstance(value, list) and value:
                    print(f"{indent}📋 {key}: [{len(value)} items]")
                    for i, item in enumerate(value[:3]):
                        print(f"{indent}   [{i}] {item}")
                    if len(value) > 3:
                        print(f"{indent}   ... and {len(value) - 3} more")
                elif value is not None and value != "":
                    print(f"{indent}🔹 {key}: {value}")
        else:
            print(f"{indent}{data}")
    
    def save_json(self, data: Dict[str, Any], filename: Optional[str], 
                  save_path: Optional[str] = None) -> None:
        """Save data to JSON file."""
        if filename == 'auto' or filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"cupra_data_{timestamp}.json"
        
        if save_path:
            os.makedirs(save_path, exist_ok=True)
            filepath = os.path.join(save_path, filename)
        else:
            filepath = filename
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False, default=str)
            print(f"\n💾 Data saved to: {filepath}")
        except Exception as e:
            print(f"❌ Failed to save JSON: {e}")
    
    def print_charge_status(self, status_data: Dict[str, Any]) -> None:
        """Print detailed charging status."""
        print("\n" + "="*60)
        print("🔋 CHARGING STATUS")
        print("="*60)
        print(f"📅 Generated: {status_data['timestamp']}")
        print(f"🔍 VIN: {status_data['vin']}")
        print(f"   Nickname: {status_data.get('nickname', 'N/A')}")
        
        domains = status_data.get('domains', {})
        
        if 'charging' in domains:
            charging = domains['charging']
            
            # Battery Status
            if 'batteryStatus' in charging:
                battery = charging['batteryStatus']
                print(f"\n📊 Battery Status:")
                print(f"   🔋 Level: {battery.get('currentSOC_pct', 'N/A')}%")
                print(f"   🚗 Range: {battery.get('cruisingRangeElectric_km', 'N/A')} km")
                
            # Charging Status  
            if 'chargingStatus' in charging:
                charge_status = charging['chargingStatus']
                state = charge_status.get('chargingState', 'N/A')
                
                # Get real plug status from plugStatus subdomain
                plug_connection = 'N/A'
                plug_lock = 'N/A'
                external_power = 'N/A'
                
                if 'plugStatus' in charging:
                    plug_data = charging['plugStatus']
                    plug_connection = plug_data.get('plugConnectionState', 'N/A')
                    plug_lock = plug_data.get('plugLockState', 'N/A')
                    external_power = plug_data.get('externalPower', 'N/A')
                
                # Format plug status display
                if plug_connection != 'N/A':
                    if plug_lock != 'N/A':
                        plug_display = f"{plug_connection}, {plug_lock}"
                    else:
                        plug_display = plug_connection
                else:
                    plug_display = 'unknown'
                
                print(f"\n⚡ Charging Status:")
                print(f"   🔌 Plug: {plug_display}")
                if external_power != 'N/A':
                    print(f"   ⚡ External Power: {external_power}")
                print(f"   🔋 State: {state}")
                
                # Show charging indicator based on state
                if state and 'chargepurposereached' in state.lower().replace('_', ''):
                    print(f"   🟡 CHARGE COMPLETE - maintaining SOC level")
                elif state and state.lower() in ['ready', 'readyforcharging', 'readytocharge']:
                    print(f"   🟡 Ready to charge")
                elif state and (state.lower() == 'charging' or 
                               (external_power == 'active' and 'charging' in state.lower())):
                    print(f"   🟢 CHARGING IN PROGRESS")
                elif plug_connection and 'connected' in plug_connection.lower():
                    print(f"   🟡 Plugged in")
                elif plug_connection and 'disconnected' in plug_connection.lower():
                    print(f"   ⚪ Not connected")
                else:
                    print(f"   ❓ Status: {state}")
                
                # Show timestamp
                timestamp = charge_status.get('carCapturedTimestamp', 'N/A')
                if timestamp != 'N/A':
                    print(f"   🕐 Last update: {timestamp}")
            
            # Charging Settings
            if 'chargingSettings' in charging:
                settings = charging['chargingSettings']
                print(f"\n⚙️  Charging Settings:")
                print(f"   🎯 Target SOC: {settings.get('targetSOC_pct', 'N/A')}%")
                print(f"   ⚡ Max Current: {settings.get('maxChargeCurrentAC', 'N/A')}A")
        else:
            print(f"\n⚠️  No charging data available")
    
    def print_climate_status(self, status_data: Dict[str, Any]) -> None:
        """Print detailed climate status."""
        print("\n" + "="*60)
        print("🌡️ CLIMATE STATUS")
        print("="*60)
        print(f"📅 Generated: {status_data['timestamp']}")
        print(f"🔍 VIN: {status_data['vin']}")
        print(f"   Nickname: {status_data.get('nickname', 'N/A')}")
        
        domains = status_data.get('domains', {})
        
        if 'climatisation' in domains:
            climate = domains['climatisation']
            
            # Climate Status
            if 'climatisationStatus' in climate:
                status = climate['climatisationStatus']
                state = status.get('climatisationState', 'N/A')
                
                print(f"\n🌡️ Climate Control:")
                
                # Show status indicator (combines state and visual indicator)
                if state and state.lower() in ['heating', 'cooling', 'ventilation', 'on']:
                    print(f"   🟢 ACTIVE ({state})")
                elif state and state.lower() in ['off', 'inactive']:
                    print(f"   ⚪ Off")
                else:
                    print(f"   ❓ {state}")
                
                # Show timestamp
                timestamp = status.get('carCapturedTimestamp', 'N/A')
                if timestamp != 'N/A':
                    print(f"   🕐 Last update: {timestamp}")
            
            # Climate Settings
            if 'climatisationSettings' in climate:
                settings = climate['climatisationSettings']
                print(f"\n⚙️  Climate Settings:")
                
                # Temperature settings (show both C and F for convenience)
                temp_c = settings.get('targetTemperature_C', 'N/A')
                temp_f = settings.get('targetTemperature_F', 'N/A')
                
                if temp_c != 'N/A' and temp_f != 'N/A':
                    print(f"   🌡️ Target Temperature: {temp_c}°C ({temp_f}°F)")
                elif temp_c != 'N/A':
                    print(f"   🌡️ Target Temperature: {temp_c}°C")
                elif temp_f != 'N/A':
                    print(f"   🌡️ Target Temperature: {temp_f}°F")
                else:
                    print(f"   🌡️ Target Temperature: N/A")
        else:
            print(f"\n⚠️  No climate data available")
    
    def cmd_status(self, args, api: CupraAPI) -> int:
        """Handle status subcommand."""
        domains = None
        if args.domains:
            domains = [d.strip() for d in args.domains.split(',')]
        
        try:
            status_data = api.get_vehicle_status(domains)
            
            # Print formatted output
            self.print_status(status_data, brief=args.brief)
            
            # Save JSON if requested
            if args.save_json is not None:
                save_path = self.config.get('defaults.output.save_path') if self.config else None
                self.save_json(status_data, args.save_json, save_path)
            
            return 0
            
        except Exception as e:
            print(f"❌ Error getting status: {e}")
            return 1
    
    def cmd_charge(self, args, api: CupraAPI) -> int:
        """Handle charge subcommand."""
        if args.action == 'status':
            # Show detailed charging status
            try:
                status_data = api.get_vehicle_status(['charging'])
                # Print detailed charging info instead of brief
                self.print_charge_status(status_data)
                return 0
            except Exception as e:
                print(f"❌ Error getting charge status: {e}")
                return 1
        
        elif args.action == 'set':
            # Set charging parameters
            if not (args.target_soc or args.max_current):
                print("❌ No settings specified. Use --target-soc or --max-current")
                return 1
            
            success = True
            if args.target_soc:
                ok, msg = api.set_charge_target_soc(args.target_soc)
                print(f"{'✅' if ok else '❌'} {msg}")
                success &= ok
            
            if args.max_current:
                ok, msg = api.set_charge_max_current(args.max_current)
                print(f"{'✅' if ok else '❌'} {msg}")
                success &= ok
            
            return 0 if success else 1
        
        else:
            # Start/stop charging
            overall_success = True
            
            # First, set any charging parameters if specified
            if args.target_soc:
                ok, msg = api.set_charge_target_soc(args.target_soc)
                print(f"{'✅' if ok else '❌'} Target SOC: {msg}")
                overall_success &= ok
            
            if args.max_current:
                ok, msg = api.set_charge_max_current(args.max_current)
                print(f"{'✅' if ok else '❌'} Max Current: {msg}")
                overall_success &= ok
            
            # Then execute the charging command
            success, message = api.control_charging(args.action)
            print(f"{'✅' if success else '❌'} Charging: {message}")
            overall_success &= success
            
            return 0 if overall_success else 1
    
    def cmd_climate(self, args, api: CupraAPI) -> int:
        """Handle climate subcommand."""
        if args.action == 'status':
            # Show detailed climate status
            try:
                status_data = api.get_vehicle_status(['climatisation'])
                self.print_climate_status(status_data)
                return 0
            except Exception as e:
                print(f"❌ Error getting climate status: {e}")
                return 1
        else:
            # Start/stop climate
            if args.temperature:
                print("⚠️  Temperature setting not currently supported by API")
            
            success, message = api.control_climatisation(args.action)
            print(f"{'✅' if success else '❌'} {message}")
            return 0 if success else 1
    
    def cmd_lock(self, args, api: CupraAPI) -> int:
        """Handle lock subcommand."""
        if args.action == 'status':
            # Show only access/lock status
            try:
                status_data = api.get_vehicle_status(['access'])
                self.print_status(status_data, brief=False)
                return 0
            except Exception as e:
                print(f"❌ Error getting lock status: {e}")
                return 1
        else:
            print("❌ Lock/unlock control not yet implemented")
            return 1
    
    def cmd_discover(self, args, api: CupraAPI) -> int:
        """Handle discover subcommand to find all available domains and data."""
        try:
            print("\n" + "="*60)
            print("🔍 DISCOVERING VEHICLE DOMAINS")
            print("="*60)
            
            # Get all available data without filtering domains
            status_data = api.get_vehicle_status()
            
            print(f"\n📊 Discovery Results:")
            print(f"   🚗 Vehicle: {status_data['vin']}")
            print(f"   📝 Nickname: {status_data.get('nickname', 'N/A')}")
            
            domains = status_data.get('domains', {})
            if domains:
                print(f"\n📦 Found {len(domains)} domains:")
                
                # Categorize domains by type for better understanding
                known_domains = ['charging', 'climatisation', 'access', 'status', 'parking']
                vehicle_info_domains = ['measurements', 'readiness', 'maintenance', 'fuelStatus']
                
                for domain_name, domain_data in domains.items():
                    if domain_name in known_domains:
                        status = "✅ Currently implemented"
                    elif domain_name in vehicle_info_domains:
                        status = "🔶 Partially implemented"
                    else:
                        status = "🆕 New domain discovered!"
                    
                    print(f"\n📁 {domain_name.upper()} - {status}")
                    print(f"   📊 Data components: {len(domain_data)} items")
                    
                    # Show component names
                    components = list(domain_data.keys())
                    if components:
                        print(f"   🔹 Components: {', '.join(components)}")
                        
                        # Show sample data structure for unknown domains
                        if domain_name not in known_domains:
                            print(f"   📋 Sample data structure:")
                            for comp_name, comp_data in list(domain_data.items())[:2]:
                                if isinstance(comp_data, dict) and comp_data:
                                    attrs = list(comp_data.keys())[:3]
                                    print(f"      • {comp_name}: {', '.join(attrs)}{'...' if len(comp_data) > 3 else ''}")
                    print("-" * 40)
                
                # Save detailed data if requested
                if args.save_json is not None:
                    save_path = self.config.get('defaults.output.save_path') if self.config else None
                    filename = args.save_json if args.save_json != 'auto' else f"cupra_discovery_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                    self.save_json(status_data, filename, save_path)
                
                # Provide recommendations
                print(f"\n💡 RECOMMENDATIONS:")
                print(f"   Based on discovery, consider implementing:")
                
                new_domains = [d for d in domains.keys() if d not in known_domains]
                if new_domains:
                    print(f"   🆕 New domains found: {', '.join(new_domains)}")
                
                missing_standard = [d for d in vehicle_info_domains if d not in domains.keys()]
                if missing_standard:
                    print(f"   ❓ Standard domains not found: {', '.join(missing_standard)}")
                    print(f"      (May not be available for your vehicle model)")
                
                print(f"\n   🔧 To implement new domains, update the _extract_domain_data method")
                print(f"   📊 Full data structure saved to JSON for analysis")
            
            else:
                print(f"\n⚠️  No domains discovered. This may indicate:")
                print(f"   • Vehicle is offline")
                print(f"   • API connection issue")
                print(f"   • Limited data availability")
            
            return 0
            
        except Exception as e:
            print(f"❌ Error during discovery: {e}")
            return 1
    
    def run(self, argv=None) -> int:
        """Run the CLI application."""
        parser = self.create_parser()
        args = parser.parse_args(argv)
        
        # Handle config creation
        if args.create_config:
            config = CupraConfig()
            config.create_example_config()
            return 0
        
        # Check if subcommand provided
        if not args.subcommand:
            parser.print_help()
            return 0
        
        # Load configuration
        self.config = CupraConfig(args.config)
        
        # Get credentials
        username, password = self.get_credentials(args)
        if not username or not password:
            print("❌ Username and password are required")
            return 1
        
        # Get VIN from args or config
        vin = args.vin or self.config.get('vehicle.vin')
        
        # Get service from args or config
        service = args.service or self.config.get('connection.service', 'MY_CUPRA')
        
        # Initialize API
        api = CupraAPI(username, password, vin, service, args.debug)
        
        # Connect
        if not api.connect():
            return 1
        
        # Execute subcommand
        if args.subcommand == 'status':
            return self.cmd_status(args, api)
        elif args.subcommand == 'charge':
            return self.cmd_charge(args, api)
        elif args.subcommand == 'climate':
            return self.cmd_climate(args, api)
        elif args.subcommand == 'lock':
            return self.cmd_lock(args, api)
        elif args.subcommand == 'discover':
            return self.cmd_discover(args, api)
        else:
            print(f"❌ Unknown subcommand: {args.subcommand}")
            return 1


def main():
    """Main entry point."""
    cli = CupraCLI()
    sys.exit(cli.run())


if __name__ == "__main__":
    main()