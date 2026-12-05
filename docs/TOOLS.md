# All 218 OCEAN tools

Auto-generated from the code (46 modules). Every tool is a Python function in `ocean/` with an
`@tool(...)` description — that description is what Gemini reads to decide when to call it.

| Area | Tools |
|---|---|
| [3D holograms](#3d-holograms) | 18 |
| [AI images, video & skills](#ai-images-video--skills) | 5 |
| [Apps, web & music](#apps-web--music) | 10 |
| [Camera, gestures & Face ID](#camera-gestures--face-id) | 6 |
| [Coding & websites](#coding--websites) | 8 |
| [Connectors (MCP)](#connectors-mcp) | 5 |
| [Creator tools](#creator-tools) | 6 |
| [Daily life & routines](#daily-life--routines) | 13 |
| [Documents & files](#documents--files) | 4 |
| [Email](#email) | 12 |
| [Files](#files) | 15 |
| [Google Drive](#google-drive) | 6 |
| [Google account](#google-account) | 1 |
| [Laptop & system](#laptop--system) | 10 |
| [Memory](#memory) | 6 |
| [OCEAN Browser panel](#ocean-browser-panel) | 9 |
| [OCEAN Shield (security)](#ocean-shield-security) | 9 |
| [Phone](#phone) | 3 |
| [Screen, mouse & keyboard](#screen-mouse--keyboard) | 8 |
| [Self-upgrade](#self-upgrade) | 5 |
| [Study tutor](#study-tutor) | 7 |
| [Video & photo studio](#video--photo-studio) | 18 |
| [Voice ID](#voice-id) | 2 |
| [Web & research](#web--research) | 8 |
| [WhatsApp & Instagram](#whatsapp--instagram) | 11 |
| [Window & screen share](#window--screen-share) | 3 |
| [YouTube](#youtube) | 10 |

## 3D holograms

| Tool | Module | What it does |
|---|---|---|
| `holo_model` | `holo` | Draw/design anything in 3D as a glowing glass hologram in OCEAN's HUD, built live from code in a second or two (bat and ball, bed, car, house, phone…). |
| `holo_modify` | `holo` | Change the current hologram, e.g. |
| `holo_sketch_to_3d` | `holo` | Turn the user's air-drawing (sketch made with hand gestures in the HOLO column) into a proper 3D glass hologram: OCEAN looks at the sketch, recognises the object and builds it in 3D. |
| `holo_edit` | `holo` | Edit the SELECTED hologram part (the user taps/pinches a part, or use holo_select first). |
| `holo_select` | `holo` | Select a hologram part by its name/label (e.g. |
| `holo_display` | `holo` | Change how the hologram looks or behaves: view mode, exploded view, size labels, full screen, gesture guide, auto-rotate, undo, redo. |
| `holo_library` | `holo` | Load a ready-made animated hologram instantly (no internet): Solar system, Atom, DNA helix, Drone, Windmill, Car, Robot, House. |
| `holo_animate` | `holo` | Animate the current hologram from a description, e.g. |
| `holo_drop` | `holo` | Drop every part of the hologram with gravity (physics demo: falls and bounces). |
| `holo_from_photo` | `holo` | Make a 3D hologram from a PHOTO: of an object held up to the CAMERA, what's on the SCREEN, or an image FILE. |
| `holo_explain` | `holo` | Explain the selected hologram part (or the whole model): what it is and what it does, like a teacher. |
| `holo_save` | `holo` | Save the current hologram to OCEAN's gallery. |
| `holo_gallery` | `holo` | List or open holograms saved in the gallery. |
| `holo_export` | `holo` | Export the current hologram as a 3D-printable STL or OBJ file (only when the user asks). |
| `holo_turntable` | `holo` | Record a 6-second 360-degree turntable video of the hologram (9:16, for reels). |
| `holo_picture` | `holo` | Save a PNG picture of the hologram. |
| `holo_paint` | `holo` | Colour / paint the current hologram nicely (walls, roofs, roads, trees, glass, people, cars get fitting colours) — e.g. |
| `holo_focus` | `holo` | Fly the hologram camera to a part and zoom in on it (e.g. |

## AI images, video & skills

| Tool | Module | What it does |
|---|---|---|
| `skill_list` | `creative` | List the creator SKILLS OCEAN has (playbooks: viral hooks, reel scripts, captions & hashtags, YouTube SEO/titles/chapters, thumbnails, storytelling, carousels, content calendars, analytics readouts…). |
| `use_skill` | `creative` | USE one of the creator skills on a task — OCEAN follows the skill's full playbook. |
| `image_styles` | `creative` | List OCEAN's IMAGE/VIDEO STYLES (anime, Ghibli, Pixar 3D, cinematic, realistic, devotional, Madhubani, Ravi Varma, cyberpunk, armor/suit design like Iron Man, character sheet, logo, thumbnail, pixel art …). |
| `generate_image` | `creative` | GENERATE an AI IMAGE from a description (free FLUX model) — photos, posters, characters (Krishna, Karna…), scenes, logos, backgrounds. |
| `generate_video` | `creative` | GENERATE a short AI VIDEO clip (2-5 s, 9:16) with the free Wan 2.2 model: from a text description (OCEAN first makes an image) or by animating a photo/image file. |

## Apps, web & music

| Tool | Module | What it does |
|---|---|---|
| `open_app` | `apps` | Open / launch any installed app by name (Chrome, VLC, Blender, Word, Settings, Calculator, Spotify...). |
| `close_app` | `apps` | Close an app (all its windows) by name, e.g. |
| `open_url` | `apps` | Open a website / URL in the browser. |
| `web_search` | `apps` | Google something in the browser (for the user to see). |
| `youtube_search` | `apps` | Search YouTube and show the results page ('YouTube pe X search karo / dhoondo'). |
| `play_youtube` | `apps` | Play a song/video on YouTube directly. |
| `youtube_skip_ad` | `apps` | Skip the YouTube ad that is on screen now (looks for the Skip button for ~30 s and clicks it). |
| `open_my_youtube_channel` | `apps` | Open the user's own YouTube channel or YouTube Studio. |
| `play_in_vlc` | `apps` | Play a video or audio file in VLC. |
| `run_command` | `apps` | Run a PowerShell command on this PC and return its output (for anything no other tool covers). |

## Camera, gestures & Face ID

| Tool | Module | What it does |
|---|---|---|
| `lens_identify` | `lens` | OCEAN LENS (like Google Lens): look through the webcam (or at the screen) and identify EXACTLY what object the user is showing — brand, model, product, plant/animal species, food, landmark, text — using vision + live Google search, in ~3-5 s. |
| `lens_details` | `lens` | OCEAN LENS details: after lens_identify, search Google about that object and give the full useful info in ~6-7 s — what it is, how it works / uses, key specs or ingredients, price in India, pros/cons, tips. |
| `gesture_control` | `vision` | Turn Tony-Stark hand-gesture control on/off. |
| `camera_vision` | `vision` | Open or close the webcam so OCEAN can see the user / what they hold (live video goes to OCEAN). |
| `face_scan` | `vision` | Face scan: first time it enrolls the owner's face (sets up Face ID); afterwards it verifies who is at the laptop. |
| `lock_ocean` | `vision` | Lock OCEAN behind Face ID right now (the HUD hides until the owner's face is recognised). |

## Coding & websites

| Tool | Module | What it does |
|---|---|---|
| `code_task` | `coder` | CODING MODE: build or fix real software end to end like a senior engineer — apps, websites, Android APKs, games, scripts, Chrome extensions, bots, APIs, AI apps, bug fixes in an existing project. |
| `code_status` | `coder` | Progress of the current / last coding job (what OCEAN's coder is doing right now). |
| `code_stop` | `coder` | Stop the running coding job. |
| `open_project` | `coder` | Open a coding project: in VS Code, in File Explorer, or run it (opens index.html / the APK folder / starts it). |
| `set_mode` | `coder` | Turn OCEAN's special modes on or off: coding mode (builds apps/websites/APKs, fixes code) and study mode (personal teacher). |
| `github_install` | `github` | Install / set up a project from GITHUB when the owner gives a GitHub link or repo name ('ye GitHub repo install karo', 'is link wala tool laptop pe daal do', 'isko apne andar add karo'). |
| `github_install_status` | `github` | Progress of the current GitHub install. |
| `website_studio` | `webstudio` | WEBSITE STUDIO: build a stunning complete website by yourself (free) — glassmorphism, 3D-looking, animated, modern, for any purpose (shop, portfolio, business, landing page, event, fan page…). |

## Connectors (MCP)

| Tool | Module | What it does |
|---|---|---|
| `connector_add` | `connectors` | ADD a CONNECTOR to OCEAN (MCP servers): ready names — elevenlabs, fetch, deepwiki, playwright, filesystem, memory, time, github, notion, huggingface — OR any MCP server by URL (https://…/mcp) or command ('npx -y some-mcp-server'). |
| `connector_list` | `connectors` | List OCEAN's connectors (added ones + ready presets that can be added). |
| `connector_tools` | `connectors` | See what a connector can do (its tools and their inputs). |
| `connector_call` | `connectors` | USE a connector: run one of its tools with arguments (JSON object). |
| `connector_remove` | `connectors` | Remove a connector from OCEAN. |

## Creator tools

| Tool | Module | What it does |
|---|---|---|
| `write_viral_hooks` | `creator` | Write scroll-stopping viral hooks (first 3 seconds) for a video/reel/short, scored and ranked, and save them to a file. |
| `write_video_script` | `creator` | Write a full ready-to-record video script (hook, beats with VO + on-screen text + visuals, payoff, CTA, titles, thumbnail text, tags) (shown on screen; saved only if asked). |
| `freelance_proposal` | `freelance` | Write a winning FREELANCE PROPOSAL / cover letter for a job post (Upwork, Fiverr buyer request, LinkedIn, email). |
| `freelance_gig` | `freelance` | Create a complete FIVERR GIG for a service: SEO title, description, 3 packages (Basic/Standard/Premium with price, delivery, revisions), search tags, FAQ, buyer requirements, and gig image text ideas. |
| `make_invoice` | `freelance` | Make a professional PDF INVOICE for a freelance client (opens it; with email_to it is emailed WITH the PDF attached, then deleted). |
| `youtube_package` | `freelance` | Full YOUTUBE PACKAGE for one video idea (long video or Short): 3 click-worthy titles, the complete script with hook + retention beats, description with chapters, tags, thumbnail text + design brief, pinned comment. |

## Daily life & routines

| Tool | Module | What it does |
|---|---|---|
| `set_reminder` | `daily` | Set a reminder / alarm the user asked for: in N minutes, or at a clock time today/tomorrow (e.g. |
| `reminders` | `daily` | List or cancel reminders. |
| `morning_briefing` | `daily` | Morning briefing: date & time, weather, battery/RAM health, today's reminders, unread email count, and a short motivating line. |
| `laptop_doctor` | `daily` | Laptop doctor: find why the laptop is slow (heavy apps, RAM, disk, startup apps, temp/junk size) and, ONLY after the user says yes, clean temp files. |
| `run_routine` | `daily` | Run a routine (several actions at once): built-in 'study mode', 'edit mode', 'chill mode', 'sleep mode', or one the user created. |
| `save_routine` | `daily` | Create or change a routine — ONLY when the user asks to save one. |
| `sort_downloads` | `daily` | Sort the Downloads folder into Videos / Images / Documents / Audio / Archives / Installers subfolders. |
| `battery_saver` | `daily` | Battery saver on/off: dims the screen, lowers volume and turns off camera/hand tracking to save power. |
| `screen_record` | `daily` | Start or stop recording the screen to Videos\OCEAN Recordings (only when the user asks). |
| `solve_drawing` | `daily` | Solve the maths / question the user wrote in the air on the hologram whiteboard (with hand gestures). |
| `presentation_mode` | `daily` | Presentation mode: hand flick right = next slide, flick left = previous, open palm held 1 s = play/pause. |
| `youtube_report` | `daily` | YouTube channel report from public data: subscribers + latest videos with views. |
| `make_thumbnail` | `daily` | Make a YouTube thumbnail (1280x720): free AI background image + bold title text. |

## Documents & files

| Tool | Module | What it does |
|---|---|---|
| `make_document` | `docs` | Make a real document file: Excel (.xlsx), PDF or Word (.docx), in a 'simple', 'designed' or 'decorative' look. |
| `make_file` | `files_any` | Make ANY file type the owner asks for (except Excel/PDF/Word — use make_document for those): PowerPoint slides (.pptx, themed), a web page (.html), .txt, .md, .csv, .json, .xml, .yaml, code files (.py .js .css .sql .java …), subtitles (.srt), calendar invite (.ics), contact card (.vcf), scripts (.bat .ps1) and more. |
| `save_output` | `outputs` | Save the last thing OCEAN made (hooks, script, notes, quiz, flashcards, solution, plan, research…) to a file. |
| `compose_writing` | `writer` | WRITER BRAIN: write a complete, well-structured, beautifully formatted piece (email, letter, report, guide, article, proposal…) of a given length using the strong text model. |

## Email

| Tool | Module | What it does |
|---|---|---|
| `email_inbox` | `mail` | Check the user's email inbox: latest or unread emails (sender, subject, date, short preview), optionally searching by sender or words. |
| `email_read` | `mail` | Open and read one email fully by its id (from email_inbox). |
| `email_send` | `mail` | Send a new email from the user's account — by default as a beautifully designed HTML email (gradient header, clean card; write the body with light markdown: ## headings, **bold**, - bullets, links). |
| `email_made_file` | `mail` | Email a file OCEAN MADE (image, video, studio output, document) straight to someone, then delete it from the laptop (owner's rule: no copies kept). |
| `email_reply` | `mail` | Reply to an email by id. |
| `email_manage` | `mail` | Manage emails: mark read/unread, archive, star, or move to Trash (no confirmation needed; Trash is undoable). |
| `email_summary` | `mail_more` | Read emails and SUMMARISE them for the owner in simple words ('Boss, is email mein ye likha hai…'): one email by id, or the latest / unread ones (optionally a Gmail search like 'from:amazon' or 'newer_than:1d'). |
| `email_draft` | `mail_more` | Save an email as a Gmail DRAFT (not sent) — the owner can send it later from Gmail, or you can send it. |
| `email_forward` | `mail_more` | Forward an email (by id) to someone, optionally with a short note on top. |
| `email_attachments` | `mail_more` | Download the attachments of an email (by id) to Downloads/OCEAN Mail and return their paths. |
| `email_drafts` | `mail_more` | List the owner's Gmail drafts (subject, to), or send / delete one draft by its id. |
| `email_styles` | `styles` | List OCEAN's 100 email/document styles with the mood each fits, so you can pick the right one (or tell the owner a few to choose from). |

## Files

| Tool | Module | What it does |
|---|---|---|
| `find_files` | `files` | Search the whole laptop for files or folders by name words (instant, uses OCEAN's index). |
| `recent_context` | `files` | What the user was just doing with OCEAN: the song/video playing now, the last file found/opened/moved, the last folder listed and the last search results. |
| `file_info` | `files` | Detailed info about a file or folder: size in MB/GB, type, created/modified dates, item count for folders. |
| `list_folder` | `files` | List what is inside a folder (names, sizes), newest first. |
| `open_path` | `files` | Open a file or folder with its default app (or reveal it in Explorer). |
| `move_files` | `files` | Move files/folders to another place. |
| `copy_files` | `files` | Copy files/folders to another place. |
| `delete_files` | `files` | Delete files/folders by sending them to the Recycle Bin (recoverable). |
| `rename` | `files` | Rename a file or folder. |
| `create_folder` | `files` | Create a new folder. |
| `read_text_file` | `files` | Read a text/code file's contents (first ~6000 chars). |
| `write_text_file` | `files` | Write (or append to) a text file. |
| `largest_files` | `files` | Biggest files on the laptop (or in a folder) — useful to free up space. |
| `recent_files` | `files` | Files changed most recently on the laptop. |
| `storage_overview` | `files` | Overview of the laptop's storage: drives and how many files OCEAN knows by type. |

## Google Drive

| Tool | Module | What it does |
|---|---|---|
| `drive_files` | `drive` | Google Drive: list recent files or search by name/words (optionally inside a folder). |
| `drive_upload` | `drive` | Upload a file from this laptop to Google Drive (optionally into a folder, created if missing). |
| `drive_download` | `drive` | Download a file from Google Drive to the laptop's Downloads folder (Google Docs/Sheets/Slides are exported). |
| `drive_new_folder` | `drive` | Create a folder in Google Drive. |
| `drive_share` | `drive` | Share a Drive file: get an 'anyone with the link can view' link, or share with a person's email. |
| `drive_trash` | `drive` | Move a Drive file to the Drive trash (recoverable for 30 days). |

## Google account

| Tool | Module | What it does |
|---|---|---|
| `google_connect` | `gapi` | Connect (or reconnect) the owner's Google account so OCEAN can manage Gmail and Google Drive. |

## Laptop & system

| Tool | Module | What it does |
|---|---|---|
| `system_status` | `system` | Full laptop health report: CPU, RAM, battery, disks, uptime and the top processes using memory/CPU. |
| `internet_speed` | `system` | Measure internet speed RIGHT NOW in about 3 seconds (download Mbps, upload Mbps, ping ms) using Cloudflare. |
| `network_info` | `system` | Wi-Fi / network details: connected network name, signal, local IP, whether internet works. |
| `set_volume` | `system` | Set, change or mute the speaker volume. |
| `set_brightness` | `system` | Set or change screen brightness. |
| `media_control` | `system` | Control whatever media is playing (YouTube, Spotify, VLC...) with media keys. |
| `power` | `system` | Lock, sleep, restart, shut down or sign out of the PC. |
| `list_processes` | `system` | List running apps/processes, optionally filtered by name, with RAM use. |
| `clipboard` | `system` | Get or set clipboard text. |
| `date_time` | `system` | Current date and time on this PC. |

## Memory

| Tool | Module | What it does |
|---|---|---|
| `remember` | `memory` | Remember something permanently in OCEAN's local memory — ONLY when the user explicitly says to remember it ('yaad rakho', 'remember this'). |
| `recall_memory` | `memory` | Search OCEAN's long-term memory (facts + diary) for anything about a topic. |
| `forget` | `memory` | Forget remembered facts containing these words (the user asked OCEAN to forget something). |
| `recent_activity` | `recent` | What OCEAN did recently (files made with their paths, emails sent, YouTube data, uploads, songs played) — instant. |
| `learn_lesson` | `learn` | Remember a lesson the owner taught you (a correction, a preference, a better way to do something) so you do it right every time from now on. |
| `lessons_learned` | `learn` | List what you have learned from the owner, or forget a lesson (by words in it). |

## OCEAN Browser panel

| Tool | Module | What it does |
|---|---|---|
| `browser_open` | `browser` | Open a website in OCEAN's OWN browser panel (right side of the screen) — use this whenever the owner wants you to DO something on a website yourself (search, open a page, fill a form, check something, read it out) or says 'browser mein khol ke…', 'tum khud karo', 'side panel'. |
| `browser_read` | `browser` | Read the current page in OCEAN's browser panel again: numbered elements (buttons, links, boxes) + visible text. |
| `browser_click` | `browser` | Click something in OCEAN's browser panel — by its number from browser_open/browser_read, or by its visible text. |
| `browser_type` | `browser` | Type text into a box in OCEAN's browser panel (search box, form field, comment box). |
| `browser_key` | `browser` | Press a key in OCEAN's browser panel: Enter, Tab, Escape, Backspace, ArrowDown/Up, PageDown/Up, Home, End, Space. |
| `browser_scroll` | `browser` | Scroll the page in OCEAN's browser panel. |
| `browser_nav` | `browser` | Go back / forward / reload in OCEAN's browser panel. |
| `browser_look` | `browser` | Look at OCEAN's browser panel like a screenshot and answer a question about it (pictures, layout, charts, videos, captchas, anything the text read can't tell). |
| `browser_close` | `browser` | Close OCEAN's browser panel (logins stay saved for next time). |

## OCEAN Shield (security)

| Tool | Module | What it does |
|---|---|---|
| `security_status` | `security` | OCEAN Shield health card for THIS laptop: Defender on/off, real-time protection, tamper protection, virus definitions age, last scans, firewall, recent threats, OCEAN's own integrity and a 0-100 safety score. |
| `security_audit` | `security` | OCEAN Shield audit: finds weak points of THIS laptop (Defender settings, firewall, old SMBv1, Remote Desktop, Guest account, UAC, ports open to the network, startup programs, OCEAN's own safety) and gives the fix key for each. |
| `security_harden` | `security` | OCEAN Shield: apply security fixes on THIS laptop (Windows shows one admin prompt — the owner clicks Yes). |
| `security_scan` | `security` | OCEAN Shield virus scan with Microsoft Defender, in the background (OCEAN says when it finishes). |
| `security_threats` | `security` | OCEAN Shield: viruses / malware Defender found on THIS laptop (last N days) and what happened to them. |
| `security_update` | `security` | OCEAN Shield security updates from official sources only: Defender virus definitions, Windows Update (opens it and starts checking), and app updates via winget (apps=true upgrades all apps silently). |
| `security_tool_install` | `security` | OCEAN Shield: install an official Microsoft (Sysinternals) defence tool via winget. |
| `security_watch` | `security` | OCEAN Shield background guard: scans new downloads instantly, alerts (HUD + Telegram) when Defender or the firewall is switched off, a new program opens a network port or adds itself to startup, Defender catches something, or OCEAN's own safety files are edited. |
| `security_threat_hunt` | `security` | OCEAN Shield THREAT HUNT on this laptop right now: unsigned programs running from Temp / Downloads / AppData (where cookie & password stealers run), remote-control / tunnel tools (AnyDesk, TeamViewer, ngrok, RATs), hosts file tampering, new scheduled tasks, Remote Desktop, Defender Tamper Protection. |

## Phone

| Tool | Module | What it does |
|---|---|---|
| `phone_message` | `phone` | Send a message / alert to the user's phone (Telegram) — e.g. |
| `remote_devices` | `remote` | List the phones paired with OCEAN Remote, or remove (un-pair) one, e.g. |
| `remote_control` | `remote` | REMOTE CONTROL: let the owner control this laptop and OCEAN from their phone — on the same Wi-Fi OR from anywhere over the internet (OCEAN phone app): live screen with pointer, tap/double-tap/drag, touchpad mode, shortcuts, Hindi typing, clipboard sync, send files phone->laptop (Downloads/OCEAN Phone), volume/brightness, lock/screen-off/sleep, multi-monitor, OCEAN commands. |

## Screen, mouse & keyboard

| Tool | Module | What it does |
|---|---|---|
| `look_at_screen` | `computer` | Look at the screen right now and answer a question about it (read text, describe, find something). |
| `click_on` | `computer` | Click on something visible on screen described in words, e.g. |
| `type_text` | `computer` | Type text into whatever is focused (like typing on the keyboard). |
| `press_keys` | `computer` | Press a key or shortcut, e.g. |
| `scroll` | `computer` | Scroll the window under the mouse up or down. |
| `take_screenshot` | `computer` | Take a screenshot and save it to the Pictures/Screenshots folder. |
| `focus_window` | `computer` | Switch to / bring forward a window whose title contains the text (e.g. |
| `list_windows` | `computer` | List the titles of open windows. |

## Self-upgrade

| Tool | Module | What it does |
|---|---|---|
| `self_upgrade` | `selfdev` | SELF-UPGRADE: change OCEAN's OWN code/features/UI when the user asks (e.g. |
| `self_upgrade_status` | `selfdev` | Progress of OCEAN's current self-upgrade. |
| `self_apply` | `selfdev` | Install OCEAN's upgraded version: rebuilds OCEAN.exe and restarts her (≈1-2 min). |
| `self_rollback` | `selfdev` | Undo OCEAN's last self-upgrade (go back to the previous version). |
| `self_history` | `selfdev` | List OCEAN's recent versions / self-upgrades. |

## Study tutor

| Tool | Module | What it does |
|---|---|---|
| `explain_topic` | `study` | Explain any study topic like a great teacher (intuition → definition → example → mistakes → recap) and save it as notes. |
| `make_notes` | `study` | Make study notes from a topic OR from a file (PDF/Word/photo of the book/notes). |
| `make_quiz` | `study` | Create a quiz (MCQ) on a topic or a file and quiz the user: after this returns, ask the questions ONE AT A TIME out loud, wait for each answer, say right/wrong with a one-line reason, and give the score at the end. |
| `make_flashcards` | `study` | Make flashcards (question → answer) from a topic or file; shown on screen; 'save it' also writes an Anki/Quizlet CSV. |
| `solve_problem` | `study` | Solve a homework / exam problem step by step (maths, physics, chemistry, coding, any subject). |
| `study_plan` | `study` | Make a day-by-day study plan for an exam (subjects, chapters, revision days, mock tests) (shown; saved/remembered only if the user asks). |
| `study_timer` | `study` | Start a focus/Pomodoro study timer; OCEAN tells the user when it's break time. |

## Video & photo studio

| Tool | Module | What it does |
|---|---|---|
| `media_list` | `media` | List what OCEAN made recently (images, videos, audio, PDFs) — the same list the side Gallery panel and the phone remote show. |
| `studio_setup` | `studio` | Install / repair OCEAN Studio's free editing engines (auto captions, background remover, silence cutter). |
| `studio_status` | `studio` | What OCEAN Studio can do + which engines are installed. |
| `video_convert` | `studio` | Convert a video/audio file to another format: mp4, mov, mkv, webm, avi, gif, mp3, wav, m4a (e.g. |
| `video_trim` | `studio` | Trim / cut a part of a video (keep from start to end). |
| `video_merge` | `studio` | Join / merge several videos into one (in the given order). |
| `video_resize` | `studio` | Resize a video for a platform WITHOUT cutting anything off: reel/short/tiktok (9:16), youtube (16:9), square, post (4:5). |
| `video_compress` | `studio` | Compress a video to a smaller file size (e.g. |
| `video_speed` | `studio` | Speed up or slow down a video (0.25x - 4x), audio pitch stays natural. |
| `video_add_music` | `studio` | Add background music to a video (music is looped/cut to fit, lowered under the voice, fades out at the end). |
| `video_to_gif` | `studio` | Make a GIF from a video (or a part of it). |
| `video_extract_audio` | `studio` | Take the audio out of a video as MP3. |
| `video_cut_silence` | `studio` | AUTO-EDIT: cut out the silent / dead parts of a talking video (jump-cut style, like YouTubers). |
| `video_captions` | `studio` | AUTO CAPTIONS / SUBTITLES: listens to the video (Hindi, English, Hinglish, auto-detect) and burns stylish word-by-word highlighted captions into it (Reels/Shorts style). |
| `remove_background` | `studio` | Remove the background from a photo (person / product / logo) -> transparent PNG. |
| `upscale_image` | `studio` | Make a photo sharper and bigger (2x or 4x AI upscale, Real-ESRGAN) — old / blurry / small images, thumbnails. |
| `animate_photo` | `studio` | ANIMATE A PHOTO into a smooth video clip (cinematic zoom / pan, Ken Burns) — instant and free, no AI quota. |
| `photos_to_video` | `studio` | Turn many PHOTOS into one VIDEO / slideshow: each photo animated (zoom/pan), smooth crossfades, optional background music. |

## Voice ID

| Tool | Module | What it does |
|---|---|---|
| `voice_enroll` | `voiceid` | Teach OCEAN the owner's voice (Voice ID). |
| `voice_id` | `voiceid` | Turn Voice ID (only the owner's voice) on or off, or forget the enrolled voice. |

## Web & research

| Tool | Module | What it does |
|---|---|---|
| `learn_from_video` | `videolearn` | WATCH & LEARN from a reel / video link (Instagram reel, YouTube, Shorts, X, Facebook…): OCEAN downloads it, watches it (picture + sound) and understands it. |
| `research_web` | `web` | Research a question on the live web (Google-grounded) and answer with real sources — for news, facts, comparisons, prices, 'latest' anything, or deep questions. |
| `read_webpage` | `web` | Open and read a web page (article, docs, blog, product page) and answer a question about it or summarise it. |
| `wikipedia` | `web` | Look up a topic on Wikipedia (free) and return its summary — English or Hindi. |
| `youtube_video` | `web` | Watch a public YouTube video (by link) and summarise it, take notes from it, or answer a question about it. |
| `read_document` | `web` | Read a file from the laptop — PDF, Word .docx, text/code, or a photo of notes — and answer a question, summarise it, or explain it. |
| `web_agent` | `webagent` | WEB AGENT (browser-use): OCEAN opens a real browser and does a multi-step web task by herself — compare prices across sites, find and collect info from several pages, check timings/availability, research something that needs clicking around. |
| `web_agent_status` | `webagent` | Status of the running web agent task. |

## WhatsApp & Instagram

| Tool | Module | What it does |
|---|---|---|
| `instagram_inbox` | `instagram` | Instagram: open the Direct Messages inbox in the browser and read who messaged (uses the screen). |
| `instagram_send` | `instagram` | Instagram: send a DM to a username. |
| `instagram_read` | `instagram` | Instagram: open someone's DM chat in the browser and read the latest messages (uses the screen). |
| `whatsapp_send` | `whatsapp` | Send a WhatsApp message (WhatsApp Desktop app, or WhatsApp Web as a fallback). |
| `whatsapp_find_contact` | `whatsapp` | Find a WhatsApp contact: checks the numbers saved in OCEAN and searches the WhatsApp app's chat list, so you can confirm the right person before sending. |
| `whatsapp_save_contact` | `whatsapp` | Save a WhatsApp contact's phone number in OCEAN so messages to that name go straight to the right chat. |
| `whatsapp_delete_last` | `whatsapp` | WhatsApp: delete my LAST sent message in a chat (for everyone). |
| `whatsapp_edit_last` | `whatsapp` | WhatsApp: edit my LAST sent message in a chat (WhatsApp allows edits for ~15 minutes). |
| `whatsapp_unread` | `whatsapp_more` | WhatsApp: list chats with unread messages (name, last message, time, unread count). |
| `whatsapp_read` | `whatsapp_more` | WhatsApp: open a chat and read its latest messages (to summarise or to reply). |
| `whatsapp_status` | `whatsapp_more` | WhatsApp: see who posted Status updates (recent and viewed). |

## Window & screen share

| Tool | Module | What it does |
|---|---|---|
| `screen_share` | `app` | Turn screen sharing with OCEAN on/off (OCEAN then sees the screen live). |
| `shutdown_ocean` | `app` | Shut OCEAN down: closes every app/file OCEAN opened this session (apps that were already open stay), turns off camera, hand control, screen share and mic, then OCEAN closes itself. |
| `ocean_window` | `app` | Show/hide or minimise OCEAN's own window. |

## YouTube

| Tool | Module | What it does |
|---|---|---|
| `youtube_my_channel` | `youtube` | (description built at runtime) |
| `youtube_analytics` | `youtube` | YouTube Analytics for the owner's channel: views, watch time, average view %, subscribers gained/lost, top videos for the last N days. |
| `youtube_comments` | `youtube` | Latest comments on the owner's channel (to read out or decide replies). |
| `youtube_upload` | `youtube` | Upload a video file to the owner's YouTube channel (public, private, unlisted or scheduled). |
| `youtube_update_video` | `youtube` | Change one of the owner's YouTube videos: title, description, privacy (public/private/unlisted) or schedule time. |
| `youtube_upload_status` | `youtube` | Status of OCEAN's YouTube uploads running in the background. |
| `youtube_connect` | `youtube` | Connect / reconnect one of the owner's YouTube channels (when a YouTube tool says the login expired). |
| `youtube_top` | `ytdata` | LIVE YouTube data in 2-5 seconds (real numbers, no limits): the top / trending / most-viewed videos or Shorts (reels) for any topic in India (or another country) uploaded today / this week / this month, with title, channel, views, upload time, length and link. |
| `youtube_watch` | `ytwatch` | WATCH a YouTube video yourself (you see and hear the whole video) and work from it: 'analyze' = full creator breakdown (hook, beats, style, why it works); 'similar' = write an ORIGINAL video in the same format for the owner; 'website' = build a professional website (glass effect, animations) inspired by it and open it. |
| `youtube_channel_analyze` | `ytwatch` | ANALYZE a YouTube channel (any channel or the owner's own): niche, upload rhythm, best/worst videos, what to copy or fix, growth plan, and a MONETIZATION check against YouTube Partner Program rules (how far from 1,000 subs / 4,000 hours / 10M Shorts views). |
