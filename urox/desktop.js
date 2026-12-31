// Keep assigned-site routing active across channel transitions.
pref("privacy.containers.switchDuringNavigation.enabled", true);
// Upstream separates site permissions by container only in Nightly.
pref("permissions.isolateBy.userContext", true, locked);

// Data submission, usage reporting, local telemetry archives and experiments.
pref("datareporting.policy.dataSubmissionEnabled", false, locked);
pref("datareporting.healthreport.uploadEnabled", false, locked);
pref("datareporting.usage.uploadEnabled", false, locked);
pref("toolkit.telemetry.enabled", false, locked);
pref("toolkit.telemetry.unified", false, locked);
pref("toolkit.telemetry.archive.enabled", false, locked);
pref("toolkit.telemetry.shutdownPingSender.enabled", false, locked);
pref("toolkit.telemetry.firstShutdownPing.enabled", false, locked);
pref("toolkit.telemetry.newProfilePing.enabled", false, locked);
pref("toolkit.telemetry.bhrPing.enabled", false, locked);
pref("browser.newtabpage.activity-stream.telemetry", false, locked);
pref("browser.newtabpage.activity-stream.telemetry.privatePing.enabled", false, locked);
pref("app.shield.optoutstudies.enabled", false, locked);
pref("nimbus.rollouts.enabled", false, locked);
pref("nimbus.telemetry.targetingContextEnabled", false, locked);

// Compact horizontal tabs and one navigation toolbar.
pref("browser.uidensity", 1);
pref("browser.compactmode.show", true);
pref("browser.download.autohideButton", false);
pref("browser.toolbars.bookmarks.visibility", "never");
pref("extensions.activeThemeID", "firefox-compact-dark@mozilla.org");
pref("extensions.unifiedExtensions.button.always_visible", false);
pref("sidebar.verticalTabs", false);
pref("browser.ai.control.default", "blocked", locked);
pref("browser.preferences.aiControls", false);
pref("browser.smartwindow.enabled", false, locked);
pref("browser.search.suggest.enabled", false);
pref("browser.urlbar.suggest.searches", false);

// Skip regional lookups and optional content feeds on a fresh profile.
pref("browser.region.network.url", "");
pref("browser.region.update.enabled", false);
pref("browser.newtabpage.activity-stream.widgets.enabled", false, locked);
pref("browser.newtabpage.activity-stream.widgets.system.pictureOfTheDay.enabled", false, locked);
pref("browser.urlbar.quicksuggest.enabled", false, locked);
pref("browser.urlbar.suggest.quicksuggest.all", false, locked);
pref("browser.urlbar.suggest.quicksuggest.nonsponsored", false, locked);
pref("extensions.getAddons.cache.enabled", false);
// Allow users to enable protected media when a site needs it.
pref("media.eme.enabled", false);
// Use the signed GMP manifest directly instead of querying an extra mirror.
pref("media.gmp-widevinecdm.allow-chromium-update", false);
pref("media.gmp-widevinecdm-l1.allow-chromium-update", false);

// Address bar and new tab placements.
pref("urox.localStart", true, locked);
pref("urox.sites", "[{\"name\":\"github\",\"url\":\"https://github.com/\"}]");
pref("browser.startup.homepage", "about:home");
pref("browser.startup.homepage.abouthome_cache.enabled", false);
pref("browser.newtabpage.enabled", true);
pref("browser.newtab.preload", false);
pref("browser.newtabpage.activity-stream.feeds.system.topsites", false);
pref("browser.newtabpage.activity-stream.feeds.system.recommendationprovider", false);
pref("browser.newtabpage.activity-stream.discoverystream.enabled", false);
pref("browser.urlbar.suggest.quicksuggest.sponsored", false, locked);
pref("browser.urlbar.quicksuggest.online.enabled", false, locked);
pref("browser.urlbar.sponsoredTopSites", false, locked);
pref("browser.topsites.contile.enabled", false, locked);
pref("browser.newtabpage.activity-stream.showSponsored", false, locked);
pref("browser.newtabpage.activity-stream.system.showSponsored", false, locked);
pref("browser.newtabpage.activity-stream.showSponsoredTopSites", false, locked);
pref("browser.newtabpage.activity-stream.showSponsoredCheckboxes", false, locked);
pref("browser.newtabpage.activity-stream.unifiedAds.adsFeed.enabled", false, locked);
pref("browser.newtabpage.activity-stream.unifiedAds.adsClient.enabled", false, locked);
pref("browser.newtabpage.activity-stream.unifiedAds.tiles.enabled", false, locked);
pref("browser.newtabpage.activity-stream.unifiedAds.spocs.enabled", false, locked);
pref("browser.newtabpage.activity-stream.feeds.section.topstories", false, locked);
pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.addons", false);
pref("browser.newtabpage.activity-stream.asrouter.userprefs.cfr.features", false);
pref("browser.aboutwelcome.enabled", false);
pref("browser.shell.checkDefaultBrowser", false);
pref("identity.fxaccounts.enabled", false);
pref("browser.newtabpage.activity-stream.asrouter.providers.onboarding", "{\"id\":\"onboarding\",\"enabled\":false}", locked);
pref("browser.newtabpage.activity-stream.asrouter.providers.cfr", "{\"id\":\"cfr\",\"enabled\":false}", locked);
pref("browser.newtabpage.activity-stream.asrouter.providers.messaging-experiments", "{\"id\":\"messaging-experiments\",\"enabled\":false}", locked);
