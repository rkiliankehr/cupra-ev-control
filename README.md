# Cupra WeConnect CLI

A comprehensive command-line tool for monitoring and controlling your Cupra Born through the WeConnect API. This tool provides both human-readable output and machine-readable JSON export for integration with other systems.

## Features

- 🔍 **Vehicle Status Monitoring**: Real-time battery level, range, doors/windows status, climate state
- 🔋 **Charging Control**: Start/stop charging, set target SOC, configure max current, **real-time plug connection status**
- 🔌 **Plug Status**: Live connection state (connected/disconnected, locked/unlocked), external power status
- 🌡️ **Climate Control**: Start/stop pre-conditioning
- 🔒 **Security Status**: Check doors, windows, and overall lock status
- 📊 **Data Export**: JSON output for automation and integration
- ⚙️ **Configuration File**: Store credentials and preferences in YAML

## Installation

### Prerequisites

- Python 3.7 or higher
- Cupra Born vehicle with active WeConnect services
- WeConnect ID app credentials

### Setup

1. **Clone or download this repository**

2. **Create virtual environment** (recommended):
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Create configuration file** (optional):
   ```bash
   cp cupra-config-example.yaml cupra-config.yaml
   # Edit cupra-config.yaml with your credentials
   ```

## Usage

### Command Structure
```bash
./cupractl.py [global-options] <subcommand> [subcommand-options]
```

**⚠️ Important**: Global options must come **before** the subcommand name.

### Quick Start

```bash
# Check vehicle status
./cupractl.py -u your.email@example.com -p yourpassword status

# Using config file (recommended)
./cupractl.py status

# Brief status overview
./cupractl.py status --brief

# Export to JSON
./cupractl.py status --save-json

# Target specific vehicle by VIN (global option comes first)
./cupractl.py --vin YOUR_VIN_HERE status

# Multiple global options
./cupractl.py --debug --vin YOUR_VIN_HERE --service MY_CUPRA status
```

### Subcommands

#### `status` - Monitor Vehicle
```bash
# Full status
./cupractl.py status

# Brief overview (battery, range, security)
./cupractl.py status --brief

# Specific domains only
./cupractl.py status --domains charging,access

# Save to JSON with timestamp
./cupractl.py status --save-json

# Save to specific file
./cupractl.py status --save-json my_data.json
```

#### `charge` - Charging Control
```bash
# Show detailed charging status (includes plug connection, external power)
./cupractl.py charge status

# Start charging with current settings
./cupractl.py charge start

# Set target SOC and start charging in one command
./cupractl.py charge start --target-soc 80

# Start charging with custom settings
./cupractl.py charge start --target-soc 90 --max-current 16

# Stop charging
./cupractl.py charge stop

# Stop charging and update target for next session
./cupractl.py charge stop --target-soc 80

# Only update settings without starting/stopping
./cupractl.py charge set --target-soc 80
./cupractl.py charge set --max-current 16
```

**Charging Parameter Options:**
- **`--target-soc`**: Set target SOC percentage (valid: 50,60,70,80,90,100)
- **`--max-current`**: Set max AC current (valid: 6,10,13,16,20,25,32)
- **Combined Usage**: Parameters can be used with `start`, `stop`, or `set` actions

**Charging Session Behavior:**
The Cupra Born manages charging through **sessions** for safety and convenience:

- **Active Session**: When charging is running, `set` commands update the current session immediately
- **No Session**: After `stop`, `set` commands only prepare settings for the next session (won't start charging)
- **Session Control**: Only `start` creates/resumes a charging session

**Usage Patterns:**
- **`charge start --target-soc 80`**: Start new charging session with target SOC
- **`charge set --target-soc 90`**: Update target in active session OR prepare for next session
- **`charge start`**: Start/resume charging with current settings
- **`charge stop`**: End current charging session
- **`charge stop --target-soc 90`**: Stop session and prepare target for next time

**Enhanced Charging Status Display:**
- **Plug Connection**: Real-time connection state (connected/disconnected, locked/unlocked)
- **External Power**: Power supply status (ready/active/not available)
- **Charging State**: Detailed state including SOC maintenance mode
- **Visual Indicators**: Color-coded status (🟢 charging, 🟡 complete, ⚪ disconnected)

#### `climate` - Climate Control
```bash
# Show detailed climate status (includes temperature settings)
./cupractl.py climate status

# Start pre-conditioning
./cupractl.py climate start

# Stop climate control
./cupractl.py climate stop
```

**Enhanced Climate Status Display:**
- **Climate State**: Visual indicators (⚪ Off, 🟢 Active)
- **Temperature Settings**: Current target temperature in both Celsius and Fahrenheit
- **Default Values**: Shows vehicle's preset temperature (typically 22.5°C/73.0°F)
- **Timestamps**: Last update from vehicle
- **Delay Notice**: Climate commands may take 15-60 seconds to take effect

#### `lock` - Security Status
```bash
# Check lock/door/window status
./cupractl.py lock status
```

### Global Options

**⚠️ All global options must be placed BEFORE the subcommand name.**

- `-u, --username` - WeConnect username
- `-p, --password` - WeConnect password
- `--config` - Path to config file (default: `cupra-config.yaml`)
- `--vin` - Target specific vehicle by VIN
- `--service` - Service type: `MY_CUPRA`, `WE_CONNECT`, `WE_CHARGE`
- `--debug` - Enable debug logging

**Examples with global options:**
```bash
# Correct placement - global options before subcommand
./cupractl.py --vin YOUR_VIN_HERE --debug charge start --target-soc 80
./cupractl.py --config my-config.yaml climate status

# Incorrect placement - will NOT work
./cupractl.py charge --vin YOUR_VIN_HERE start  # ❌ Wrong
./cupractl.py status --debug  # ❌ Wrong
```

## Configuration File

Create `cupra-config.yaml` to store your settings:

```yaml
credentials:
  username: "your.email@example.com"
  password: "yourpassword"  # Optional - will prompt if omitted

vehicle:
  vin: "WVWZZZ..."  # Optional - uses first vehicle if omitted

connection:
  service: "MY_CUPRA"  # Service to use

defaults:
  charge:
    target_soc: 80
    max_current: 16
  output:
    save_path: "./cupra_data"
```

## Output Formats

### Human-Readable (stdout)
The tool displays formatted output with emojis and proper indentation:
```
🔋 CHARGING STATUS
============================================================
📅 Generated: 2025-08-05T16:52:01
🔍 VIN: YOUR_VIN_HERE
   Nickname: CUPRA Born

📊 Battery Status:
   🔋 Level: 75%
   🚗 Range: 285 km

⚡ Charging Status:
   🔌 Plug: connected, locked
   ⚡ External Power: ready
   🔋 State: chargePurposeReachedAndNotConservationCharging
   🟡 CHARGE COMPLETE - maintaining SOC level
   🕐 Last update: 2025-08-05T14:37:31+00:00
```

**Climate Status Example:**
```
🌡️ CLIMATE STATUS
============================================================
📅 Generated: 2025-08-06T12:53:55
🔍 VIN: YOUR_VIN_HERE
   Nickname: CUPRA Born

🌡️ Climate Control:
   ⚪ Off
   🕐 Last update: 2025-08-06T10:49:53+00:00

⚙️  Climate Settings:
   🌡️ Target Temperature: 22.5°C (73.0°F)
```

### Machine-Readable (JSON)
Use `--save-json` to export complete data:
```json
{
  "vin": "YOUR_VIN_HERE",
  "timestamp": "2025-08-05T16:52:01",
  "domains": {
    "charging": {
      "batteryStatus": {
        "currentSOC_pct": 75,
        "cruisingRangeElectric_km": 285
      },
      "chargingStatus": {
        "chargingState": "chargePurposeReachedAndNotConservationCharging",
        "carCapturedTimestamp": "2025-08-05T14:37:31+00:00"
      },
      "plugStatus": {
        "plugConnectionState": "connected",
        "plugLockState": "locked",
        "externalPower": "ready",
        "carCapturedTimestamp": "2025-08-05T14:36:11+00:00"
      }
    },
    "climatisation": {
      "climatisationStatus": {
        "climatisationState": "off",
        "carCapturedTimestamp": "2025-08-06T10:49:53+00:00"
      },
      "climatisationSettings": {
        "targetTemperature_C": 22.5,
        "targetTemperature_F": 73.0,
        "temperatureUnit": "celsius"
      }
    }
  }
}
```

## WeConnect-Cupra Library

This tool uses the `weconnect-cupra-daern` library (v0.50.13+), which is a Cupra-specific fork of the WeConnect-python library with important updates:

### Why This Library?

1. **API v5 Support**: Includes fixes for the API endpoint changes that occurred in June 2024
   - Updated from v2 to v5 endpoints
   - Resolves 404 errors that affected earlier versions

2. **Cupra-Specific**: Optimized for Cupra vehicles with proper `MY_CUPRA` service support

3. **Active Maintenance**: The library is actively maintained with regular updates for API changes

### Library Details

- **Package**: `weconnect-cupra-daern`
- **Based on**: WeConnect-python by tillsteinbach
- **Cupra Fork**: Maintained by daernsinstantfortress
- **Key Features**:
  - OAuth2 authentication flow
  - Automatic token refresh
  - Domain-based data structure
  - Control operations (start/stop charging, climate)

### Important Notes

- The WeConnect API is in alpha state and may change unexpectedly
- Always use the latest version to ensure compatibility
- Some features may vary based on vehicle model and equipment

## Troubleshooting

### Authentication Issues
- Ensure you're using the same credentials as the WeConnect ID app
- Accept terms and conditions in the MyCupra app first
- Try logging into the web portal to verify credentials

### No Data Retrieved
- Vehicle must be online and connected
- Some data only updates when the vehicle is active
- Check that location services are enabled in your vehicle

### 404 Errors
This version includes the API v5 fixes. If you still encounter 404 errors:
- Update to the latest library version
- Check your vehicle is properly registered in WeConnect

### Connection Problems
- Verify internet connectivity
- Check if WeConnect services are operational
- Use `--debug` flag for detailed error information

## Security Notes

- Never commit your config file with credentials to version control
- The password field in config is optional - omit it for interactive prompt
- Credentials are only used for WeConnect API authentication

## Future Integration

The JSON export functionality makes it easy to integrate with:
- Home automation systems (Home Assistant, OpenHAB)
- Energy management systems
- Custom monitoring dashboards
- Charging optimization based on electricity prices

## License

This tool is provided as-is for personal use. Please respect Cupra's terms of service when using their API.

## Acknowledgments

- WeConnect-python library by tillsteinbach
- WeConnect-Cupra fork by daernsinstantfortress
- Cupra WeConnect API (unofficial)