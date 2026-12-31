# Native desktop network observations

31 December 2026, Linux x86-64. Run `python3 urox/scripts/network.py ../native/dist/bin/urox` from the build source. Each run creates a fresh private directory in /dev/shm, explicitly sets profile, home, temp and XDG paths, launches the GUI without automation and records 30 seconds of first run and 90 seconds idle on the local page. The script prints the directory and a host summary. Treat logs as sensitive and remove the disposable directory after inspection. No raw captures are published.

This is an application capture with Necko HTTP, resolver and socket tracing. Host names are request attempts, including redirects, without a guarantee of success. DNS rows mean resolver activity only. An already-open connection can persist without another request. This omits unrelated system services, raw packets, OS DNS transport, later timers, shutdown and actions such as browsing or enabling DRM. Network and region affect results. No telemetry upload host was identified in this sample. This cannot prove an absence of telemetry.

## Final observations

| Host | First 30 s | Idle 90 s | Why and tradeoff |
| --- | --- | --- | --- |
| firefox.settings.services.mozilla.com | HTTP | HTTP | Remote Settings startup and changesets including breach records and blocklists. Request timing and collections visible. |
| firefox-settings-attachments.cdn.mozilla.net | HTTP | HTTP | Classifier, tracking lists, certificate intermediates, revocations and add-on filters. Keep current for protection. |
| content-signature-2.cdn.mozilla.net | HTTP | — | Fetch signature chains for security data and update verification. |
| aus5.mozilla.org | HTTP | HTTP | GMP, system add-ons and app update queries include version, platform, locale and build information. A Urox request here does not establish a working signed fork update channel. |
| ciscobinary.openh264.org | HTTP | — | OpenH264 codec for web calls. Reveals platform and codec version. |
| push.services.mozilla.com | HTTP | — | Push connection used for service notifications, including settings changes. A long-lived connection can be correlated. |
| firefox-portal-detection.com | HTTP | HTTP | Plain HTTP connectivity and captive portal probes. Local networks can observe or intercept them. |
| example.org | DNS | DNS | IPv4 and IPv6 connectivity probe. |
| cloudflare-dns.com | DNS | DNS | HTTPS record availability test. |
| ipv4only.arpa | DNS | DNS | Detect DNS64/NAT64. |

The resolver also logged a configured URI for mozilla.cloudflare-dns.com. No resolution or connection to that host appeared in the trace.

## Earlier passes

All additional observed hosts are listed below. The first pass used the new UI before background changes. The second turned off region fetch, optional widgets, quick suggestions, add-on metadata caching and DRM playback by default. DRM sites may require enabling protected content. The media update service still followed a Chromium mirror redirect, so the final configuration uses the regular signed GMP manifest directly. Installed components still need security updates. The general update service and signature checks remain enabled.

| Additional host | Pass and phase | Reason |
| --- | --- | --- |
| location.services.mozilla.com | 1 first | IP-based country selection. |
| merino.services.mozilla.com | 1 first | Picture-of-the-day and framed widget feeds. |
| services.addons.mozilla.org | 1 idle | Background add-on metadata search. |
| update.googleapis.com | 1 and 2 first | Chromium component service for Widevine. |
| edgedl.me.gvt1.com | 1 first | Widevine component download redirect. |
| www.google.com | 2 first | Alternate Widevine component redirect. |

Review browser/app/profile/firefox.js, modules/libpref/init/all.js, toolkit/modules/GMPInstallManager.sys.mjs and browser/extensions/newtab/lib/Widgets/ for these defaults. Do not disable revocation, content signatures or classifier updates to reduce the count.
