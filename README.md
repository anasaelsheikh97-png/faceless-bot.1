# Faceless Shorts bot

Makes one YouTube Short per run: Claude writes the script, ElevenLabs reads it, Pexels supplies footage, FFmpeg builds the video, YouTube API uploads it. GitHub Actions runs it daily.

Change the niche in `config.yaml`. Nothing else needs editing.

## 1. Accounts and keys
- Groq API key (console.groq.com, free). Gemini (aistudio.google.com/apikey, free) Anthropic (console.anthropic.com, paid) also works: set ANTHROPIC_API_KEY instead.
- ElevenLabs API key (elevenlabs.io), pick a voice ID and put it in `config.yaml`
- Pixabay API key (pixabay.com/api/docs, free, instant). Pexels also works if you already have a key: set PEXELS_API_KEY instead.
- YouTube: in Google Cloud Console create a project, enable **YouTube Data API v3**, create an **OAuth client ID (Desktop app)**, download it as `client_secret.json`

## 2. Run it locally first
```
pip install -r requirements.txt
sudo apt install ffmpeg fonts-dejavu-core     # or: brew install ffmpeg
cp .env.example .env                          # fill in the three keys
python main.py --dry-run                      # builds output/short-*.mp4, no upload
```
Watch the video. If it looks good:
```
python auth_youtube.py                        # one-time browser login, creates token.json
python main.py                                # uploads (private by default)
```

## 3. Run it daily for free (GitHub Actions)
1. Push this folder to a **private** GitHub repo.
2. Repo Settings > Secrets > Actions, add: `GROQ_API_KEY`, `ELEVENLABS_API_KEY`, `PIXABAY_API_KEY`, `YT_TOKEN_JSON` (paste the full contents of `token.json`).
3. The workflow in `.github/workflows/daily.yml` runs every day at 15:00 UTC. Test it from the Actions tab with "Run workflow".

## Things that will trip you up
- **Unverified API projects upload as private.** YouTube locks videos from new unaudited API projects to private. Apply for an audit via the YouTube API Compliance form, or publish manually after reviewing (a good habit anyway).
- **OAuth "Testing" mode tokens expire after 7 days.** In the OAuth consent screen, set the app to "In production" so the token keeps working.
- **Quota:** an upload costs about 1,600 of the 10,000 daily units, so about 6 per day max.
- **Platform rules:** mass-produced, repetitive content can be demonetized. Keep `privacy_status: private` and review a few videos before going public. Stock footage and AI voice may need disclosure under platform rules.
- **Costs:** a few cents per video (ElevenLabs is the main one).

## TikTok / Instagram
Their APIs are restricted. Easiest route: have `main.py` save to `output/`, then use Buffer, Publer, Metricool, or a Make/n8n flow to cross-post.

## YouTube login from a phone (no computer)
Open `colab/youtube_login.ipynb` in Google Colab (colab.research.google.com > GitHub tab, or upload the file). It uses a "TVs and Limited Input devices" OAuth client, shows you a code to enter at google.com/device, and gives you the text for the `YT_TOKEN_JSON` secret.

### No Colab: log in to YouTube with GitHub Actions
1. Add repo secrets `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` (the "TVs and Limited Input devices" OAuth client).
2. Actions tab > "YouTube login (run once)" > Run workflow. Open the run, then the job log: it prints a code to enter at google.com/device.
3. After you approve, open the run's Summary page, copy the block into the secret `YT_TOKEN_JSON`, then delete the run.
