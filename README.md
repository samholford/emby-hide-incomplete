# Emby Season Tagger

Tags Emby shows via the Emby API — **Complete** if all seasons have fully aired, **Incomplete** if any season's finale hasn't aired yet. Re-running updates tags as shows progress. Tags appear immediately in the Emby UI and work with Library → Filter → Tags.

## Requirements

- Python 3.9+
- `requests` library

```bash
pip3 install -r requirements.txt
```

## Setup

### 1. Get API keys

**Emby API key**
1. Open Emby Dashboard → Advanced → API Keys
2. Click `+` to create a new key (name it e.g. `season-tagger`)
3. Copy the key

**TVDB API key**
1. Create a free account at thetvdb.com
2. Visit thetvdb.com/api-information and generate an API key

### 2. Configure the script

Edit `hide_incomplete_seasons.py` and fill in the top section:

```python
EMBY_HOST    = "http://localhost:8096"  # change if Emby runs on a different host/port
EMBY_API_KEY = "paste-your-emby-key"
TVDB_API_KEY = "paste-your-tvdb-key"
```

### 3. Run manually

```bash
cd /path/to/emby-hide-incomplete

# Dry run first — shows what would happen without touching Emby
# Set DRY_RUN = True in the script, then:
python3 hide_incomplete_seasons.py

# When happy, set DRY_RUN = False and run for real:
python3 hide_incomplete_seasons.py
```

Tags appear in Emby immediately. Filter via Library → Filter → Tags → Complete / Incomplete.

### 4. Schedule to run every 6 hours (persists through reboot)

Edit `com.user.emby-season-hider.plist` and set the paths to your `python3` binary and this repo's `hide_incomplete_seasons.py`, then install and load it:

```bash
cp com.user.emby-season-hider.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.user.emby-season-hider.plist
```

Verify it loaded:
```bash
launchctl list | grep emby-season-hider
```

View logs:
```bash
tail -f /tmp/emby-season-hider.log   # standard output
tail -f /tmp/emby-season-hider.err   # errors
```

Stop and unload:
```bash
launchctl unload ~/Library/LaunchAgents/com.user.emby-season-hider.plist
```

To re-load after editing the plist:
```bash
launchctl unload ~/Library/LaunchAgents/com.user.emby-season-hider.plist
cp com.user.emby-season-hider.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.user.emby-season-hider.plist
```

## How it works

1. Fetches all seasons from Emby
2. Groups seasons by show, skipping season 0 (Specials)
3. For each season, queries TVDB using the season's TVDB ID to find the last episode's air date
4. A show is tagged **Complete** only if every season's finale has aired; otherwise **Incomplete**
5. Previous Complete/Incomplete tags are removed before the new tag is applied

## Notes

- Seasons without a TVDB ID in Emby metadata are treated as incomplete and logged as `[no-tvdb-id]`. Fix by refreshing metadata in Emby.
- A season is treated as incomplete if the finale has no air date on TVDB, or that date is in the future, or any episode in the season is missing an air date.
- The script is safe to re-run at any time — it always overwrites previous tags with the current state.
