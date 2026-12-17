/* Visualiseur de plan Nomadia : carte animée, relecture de la journée, planning et analyse.
   Données : window.NOMADIA_PLAN (en ligne) ou window.NOMADIA_PLAN_URL (fichier JSON). Aucune dépendance hors Leaflet et Chart.js.
   Bilingue FR / EN : langue = paramètre d'URL ?lang=en, sinon attribut lang de la page, sinon français.
   Le modèle de données reste en français ; l'anglais est retrouvé à partir des codes (raisons, objectif, jours)
   ou de meta.i18n.en (titre, lieu, description, unités) quand le site de démo le fournit. */
(function () {
  "use strict";
  var REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- textes : une clé, deux langues (les deux blocs doivent avoir les mêmes clés) ---------- */
  var I18N = {
    /* i18n:fr */
    fr: {
      title: "Plan de tournées", back: "Tous les exemples",
      help_btn: "Comment lire ce plan", help_close: "Fermer l'aide", lang_nav: "Langue",
      tabs: "Vues du plan", tab_map: "Carte", tab_gantt: "Planning", tab_stats: "Analyse",
      side: "Indicateurs et ressources", groups: "Agences", routes: "Tournées", routes_hint: "cliquer pour isoler",
      map_aria: "Carte des tournées",
      lg_todo: "à venir", lg_done: "terminée", lg_late: "en retard", lg_un: "non planifiée", lg_veh: "véhicule en tournée",
      gl_visit: "intervention", gl_prio: "prioritaire", gl_late: "en retard", gl_travel: "trajet", gl_break: "pause", gl_shift: "horaires de travail",
      fig_activity: "Ressources en intervention, au fil de la journée", fig_punct: "Ponctualité des interventions",
      fig_reasons: "Pourquoi certaines ne sont pas planifiées", fig_load: "Charge de chaque ressource (heures)",
      table_open: "Voir les chiffres par ressource",
      ribbon: "Relecture de la journée", play: "Lire la journée", pause: "Mettre en pause", scrub: "Heure de la journée",
      speed: "Vitesse de lecture", slow: "lente", normal: "normale", fast: "rapide",
      resource: ["ressource", "ressources"], job: ["intervention", "interventions"], day: ["jour", "jours"], stop: ["arrêt", "arrêts"],
      goal: "Objectif : ", payload: "Requête envoyée (JSON)",
      src_sim: "SIMULATEUR local, pas un vrai calcul d'optimisation",
      src_api: function (d) { return "Plan calculé par l'API Nomadia (environnement de test)" + (d ? ", le " + d : ""); },
      k_alloc: function (pct) { return "interventions planifiées (" + pct + " %)"; },
      k_alloc_d: "Interventions placées dans une tournée, sur le total envoyé à l'API. Les autres sont listées avec leur raison dans Analyse.",
      k_used: "ressources mobilisées", k_used_d: "Ressources (techniciens, véhicules…) qui ont au moins une intervention, sur le total disponible.",
      k_km: "parcourus au total", k_km_d: "Distance totale des trajets, calculée par l'API.",
      k_travel: function (w) { return "de trajet, pour " + w + " h sur place"; }, k_travel_d: "Temps passé à rouler, comparé au temps passé chez les clients.",
      k_late: ["arrivée en retard", "arrivées en retard"], k_late_d: "Interventions qui commencent après l'heure limite promise au client.",
      k_cred_sim: "crédits (simulés)", k_cred: "crédits consommés",
      k_cred_d: "Coût de cet appel sur le compte de test : 5 + ressources × interventions planifiées. Consulter cette page ne coûte rien.",
      chip: function (g) { return "Afficher ou masquer " + g; },
      late_n: function (n) { return n + " en retard"; }, idle_res: "non mobilisée",
      osm: "les contributeurs d'OpenStreetMap",
      window: function (a, b) { return "Créneau " + a + " à " + b; },
      span_day: function (d, a, b) { return d + " de " + a + " à " + b; }, span: function (a, b) { return a + " à " + b; },
      priority: "Priorité : ", prio: { low: "basse", normal: "normale", high: "haute", critical: "critique" },
      late_arrival: "Arrivée en retard", unscheduled: "Non planifiée : ", depot: "départ des tournées",
      mode: { visit: "en intervention", travel: "en route", break: "en pause", idle: "à l'arrêt" },
      isolate: function (r) { return "Isoler " + r; }, tick: function (h) { return h + " h"; },
      travel: "Trajet", brk: "Pause", min: " min",
      on_job: ["ressource en intervention", "ressources en intervention"], ds_activity: "Ressources en intervention",
      on_time: "À l'heure", late: "En retard", unsched: "Non planifiées", pct: function (n) { return " (" + n + " %)"; },
      all_placed: "Toutes les interventions demandées ont trouvé une place dans le plan.",
      on_site: "Sur place", leg_site: "Temps sur place (couleur de l'agence ou de la ressource)", leg_travel: "Temps de trajet",
      colon: " : ", hours: "heures",
      col: { res: "Ressource", group: "Agence", jobs: "Interventions", late: "Retards", site: "Sur place (h)", travel: "Trajet (h)", km: "Km" },
      no_map: "La carte n'a pas pu se charger (Leaflet indisponible).",
      load_err: function (e) { return "Le plan n'a pas pu être chargé (" + e + "). Rechargez la page."; },
      reasons: {},
      goals: {},
      help: function (c) {
        var groupTxt = c.colorBy === "group" ? "Chaque couleur est une agence (ou un dépôt) : " + c.groupList + "."
          : c.colorBy === "resource" ? "Chaque couleur est une ressource." : "Toutes les tournées ont la même couleur ; cliquez sur une tournée pour l'isoler.";
        var h = [];
        h.push("<h3>D'où vient ce plan</h3>");
        if (c.sim) h.push('<p class="note"><b>Plan du simulateur local, pas de l\'API Nomadia.</b> Il sert à vérifier l\'affichage et les échanges sans clé ni crédit. Il ne cherche pas la meilleure solution : ne jugez pas la qualité du moteur sur cette page.</p>');
        else h.push("<p>La requête" + (c.payloadUrl ? ' (<a href="' + c.payloadUrl + '" target="_blank" rel="noopener">voir le fichier JSON envoyé</a>)' : "") +
          " a été envoyée à l'API Scheduler de Nomadia, sur l'environnement de test" + (c.computedAt ? ", le " + c.computedAt : "") +
          ". Tout ce que vous voyez (qui fait quoi, dans quel ordre, à quelle heure) est la réponse de l'API, sans retouche. Les clients, adresses et " + c.R + " sont fictifs mais réalistes.</p>");
        h.push("<p>En entrée : " + c.nRes + " " + c.R + " avec leurs horaires et compétences, " + c.nJobs + " " + c.J +
          " avec leur durée, leur créneau et leur priorité" + (c.goal ? ", et un objectif : " + c.goal.toLowerCase() : "") + ". En sortie : les tournées, et pour chaque intervention non placée, la raison.</p>");
        h.push("<h3>Faut-il une clé API pour regarder ?</h3>");
        h.push('<p class="ok">Non. Consulter cette page est gratuit et ne demande aucune clé ni aucun compte.</p>');
        h.push("<p>Une clé n'est utile que pour calculer <i>vos</i> plans avec <i>vos</i> données : c'est la clé de l'environnement de test, à créer sur le " +
          '<a href="https://scheduler-api-test.nomadia-app.com/dashboard/cles-api" target="_blank" rel="noopener">portail des clés Nomadia</a>. ' +
          "Si la carte affiche « API KEY REQUIRED », ce n'est pas Nomadia : votre navigateur montre une ancienne version de la page, rechargez-la (Ctrl + Maj + R, ou Cmd + Maj + R sur Mac).</p>");
        h.push("<h3>La carte</h3><ul><li>" + groupTxt + "</li>" +
          "<li>Rond blanc cerclé : intervention à venir. Rond plein : intervention terminée. Contour rouge : arrivée en retard. Rond gris en pointillés : intervention que l'API n'a pas pu placer.</li>" +
          "<li>Carré foncé : point de départ (agence, dépôt, hub). Petit véhicule : une ressource, à l'heure affichée en bas ; il avance dans le sens de la route, et un cercle pulse autour quand elle est en intervention.</li>" +
          (c.roads ? (c.roadsBy === "nextbillion"
            ? "<li><b>Qui calcule quoi.</b> Le plan (qui fait quoi, dans quel ordre, à quelle heure) est calculé par l'API Nomadia, avec ses propres temps de trajet, qui dépendent de l'heure de la journée : les heures et les kilomètres affichés sont les siens. Le dessin des routes est fait par NextBillion, avec le trafic habituel à l'heure de départ de chaque tournée (même jour de semaine, même heure).</li>"
            : "<li><b>Qui calcule quoi.</b> Le plan (qui fait quoi, dans quel ordre, à quelle heure) est calculé par l'API Nomadia, avec ses propres temps de trajet, qui dépendent de l'heure de la journée : les heures et les kilomètres affichés sont les siens. Le dessin des routes vient d'OSRM (OpenStreetMap), <b>sans trafic</b> : il montre le chemin probable, pas les embouteillages.</li>")
                   : "<li>Les traits relient les arrêts dans l'ordre, en ligne droite : ce n'est pas l'itinéraire routier. Les temps et distances, eux, viennent de l'API.</li>") +
          "<li>Cliquez sur une tournée (ou sur son nom à gauche) pour l'isoler ; cliquez encore pour tout revoir. Les pastilles d'agence masquent ou affichent une agence.</li></ul>");
        h.push("<h3>La frise du bas</h3><ul><li>▶ rejoue la journée ; trois vitesses. Vous pouvez aussi glisser le curseur, ou appuyer sur Espace.</li>" +
          "<li>La courbe montre combien de " + c.R + " sont en intervention à chaque instant ; la partie ambrée est le temps déjà écoulé.</li>" +
          (c.multiDay ? "<li>Sur plusieurs jours, la nuit est sautée : on passe directement au matin suivant.</li>" : "") + "</ul>");
        h.push("<h3>L'onglet Planning</h3><ul><li>Une ligne par ressource, le temps de gauche à droite. Fond gris : ses horaires de travail.</li>" +
          "<li>Bloc de couleur : une intervention (survolez-le pour le détail). Bordure foncée à gauche : intervention prioritaire. Bloc blanc à contour rouge : arrivée en retard.</li>" +
          "<li>Trait fin : trajet. Hachures : pause. Trait ambré vertical : l'heure de la frise.</li></ul>");
        h.push("<h3>L'onglet Analyse</h3><ul><li>Activité au fil de la journée, ponctualité, raisons des interventions non placées et charge de chaque ressource (sur place et en trajet).</li>" +
          "<li>« Voir les chiffres par ressource » ouvre le tableau complet, triable en cliquant sur les titres de colonnes.</li></ul>");
        h.push("<h3>Les indicateurs à gauche</h3><dl>" +
          "<dt>Planifiées</dt><dd>Interventions placées dans une tournée, sur le total demandé.</dd>" +
          "<dt>Mobilisées</dt><dd>Ressources qui ont au moins une intervention, sur le total disponible.</dd>" +
          "<dt>Km</dt><dd>Distance totale des trajets, calculée par l'API.</dd>" +
          "<dt>Heures</dt><dd>Temps de trajet, comparé au temps passé chez les clients.</dd>" +
          "<dt>Retards</dt><dd>Interventions qui commencent après l'heure limite promise au client.</dd>" +
          "<dt>Crédits</dt><dd>Ce que l'appel a coûté sur le compte de test : 5 + ressources × interventions planifiées" + (c.credits != null ? " (ici " + c.credits + ")" : "") + ". Une erreur ne coûte rien, et regarder cette page non plus.</dd></dl>");
        h.push("<h3>Pourquoi certaines interventions ne sont pas planifiées ?</h3>");
        h.push(c.un > 0 ? "<p>Ici, " + c.unTxt + " sur " + c.submitted + ". L'API donne la raison de chacune (onglet Analyse). Le plus souvent : pas assez de temps dans la journée, toutes les ressources compétentes sont déjà pleines, ou aucune n'a la compétence demandée. Ce n'est pas une panne : c'est l'information qui dit s'il faut plus de " + c.R + ", des créneaux plus larges ou une autre répartition.</p>"
          : "<p>Ici, toutes les interventions demandées ont trouvé une place.</p>");
        h.push("<h3>Essayer avec vos propres données</h3><p>Le <a href=\"https://github.com/bicher20/FSM-API-Copilote\" target=\"_blank\" rel=\"noopener\">copilote d'intégration</a> transforme un fichier Excel ou CSV (interventions et techniciens) en requête valide, montre le coût avant l'appel, puis trace le plan comme ici. Contact : Marouane Bicher, " + contactHtml() + ".</p>");
        return h.join("");
      }
    },
    /* i18n:en */
    en: {
      title: "Route plan", back: "All examples",
      help_btn: "How to read this plan", help_close: "Close help", lang_nav: "Language",
      tabs: "Plan views", tab_map: "Map", tab_gantt: "Schedule", tab_stats: "Analysis",
      side: "Key figures and resources", groups: "Branches", routes: "Routes", routes_hint: "click to isolate",
      map_aria: "Route map",
      lg_todo: "upcoming", lg_done: "done", lg_late: "late", lg_un: "unscheduled", lg_veh: "vehicle on its route",
      gl_visit: "job", gl_prio: "priority", gl_late: "late", gl_travel: "travel", gl_break: "break", gl_shift: "working hours",
      fig_activity: "Resources on a job, throughout the day", fig_punct: "Punctuality",
      fig_reasons: "Why some jobs are unscheduled", fig_load: "Workload per resource (hours)",
      table_open: "Show figures per resource",
      ribbon: "Day replay", play: "Play the day", pause: "Pause", scrub: "Time of day",
      speed: "Playback speed", slow: "slow", normal: "normal", fast: "fast",
      resource: ["resource", "resources"], job: ["job", "jobs"], day: ["day", "days"], stop: ["stop", "stops"],
      goal: "Goal: ", payload: "Request sent (JSON)",
      src_sim: "LOCAL SIMULATOR, not a real optimisation run",
      src_api: function (d) { return "Plan computed by the Nomadia API (test environment)" + (d ? ", " + d : ""); },
      k_alloc: function (pct) { return "jobs scheduled (" + pct + "%)"; },
      k_alloc_d: "Jobs placed on a route, out of all jobs sent to the API. The others are listed with their reason under Analysis.",
      k_used: "resources used", k_used_d: "Resources (technicians, vehicles…) with at least one job, out of all those available.",
      k_km: "travelled in total", k_km_d: "Total travel distance, computed by the API.",
      k_travel: function (w) { return "of travel, for " + w + " h on site"; }, k_travel_d: "Time spent driving, compared with time spent at customers' premises.",
      k_late: ["late arrival", "late arrivals"], k_late_d: "Jobs that start after the latest time promised to the customer.",
      k_cred_sim: "credits (simulated)", k_cred: "credits used",
      k_cred_d: "Cost of this call on the test account: 5 + resources × scheduled jobs. Viewing this page is free.",
      chip: function (g) { return "Show or hide " + g; },
      late_n: function (n) { return n + " late"; }, idle_res: "not used",
      osm: "OpenStreetMap contributors",
      window: function (a, b) { return "Time window " + a + "–" + b; },
      span_day: function (d, a, b) { return d + ", " + a + "–" + b; }, span: function (a, b) { return a + "–" + b; },
      priority: "Priority: ", prio: { low: "low", normal: "normal", high: "high", critical: "critical" },
      late_arrival: "Late arrival", unscheduled: "Unscheduled: ", depot: "route start point",
      mode: { visit: "on a job", travel: "on the road", break: "on a break", idle: "idle" },
      isolate: function (r) { return "Isolate " + r; }, tick: function (h) { return h + ":00"; },
      travel: "Travel", brk: "Break", min: " min",
      on_job: ["resource on a job", "resources on a job"], ds_activity: "Resources on a job",
      on_time: "On time", late: "Late", unsched: "Unscheduled", pct: function (n) { return " (" + n + "%)"; },
      all_placed: "Every requested job found a place in the plan.",
      on_site: "On site", leg_site: "Time on site (branch or resource colour)", leg_travel: "Travel time",
      colon: ": ", hours: "hours",
      col: { res: "Resource", group: "Branch", jobs: "Jobs", late: "Late", site: "On site (h)", travel: "Travel (h)", km: "km" },
      no_map: "The map could not be loaded (Leaflet unavailable).",
      load_err: function (e) { return "The plan could not be loaded (" + e + "). Please reload the page."; },
      reasons: {
        NoPossibleResources: "no resource has the required skills",
        NoValidTimeWithinSchedulingWindow: "no possible time within the scheduling window",
        AllPossibleResourcesFull: "all eligible resources are fully booked",
        PossibleResourcesNoShiftAtTime: "no eligible resource is working at that time",
        PossibleResourcesDistant: "eligible resources are too far away",
        PossibleResourcesHaveMaxJobs: "maximum number of jobs reached",
        AvailableResourcesLittleTime: "not enough time available",
        NoAvailableResourcesMaxTravel: "beyond the resources' maximum travel",
        NoAvailableResourcesMaxTravelInShift: "the maximum travel per shift would be exceeded",
        CostsOutweighJobValue: "the travel cost outweighs the job's value",
        LowValue: "the job's value is too low",
        ZeroValue: "the job's value is zero",
        JobInvalid: "the job's data is invalid",
        InvalidFixedJobsInPossibleRoute: "other fixed jobs (time or resource) block the route",
        ResourceNotPermitted: "resource not permitted for this job",
        NotCalculated: "reason not calculated (time limit)",
        UnallocatedForOtherReason: "other reason",
        Unknown: "reason not given by the API"
      },
      goals: { minimize_travel: "Minimise travel", minimize_resources: "Use as few resources as possible",
               maximize_on_time_starts: "Arrive on time", balance_workload: "Balance the workload" },
      help: function (c) {
        var groupTxt = c.colorBy === "group" ? "Each colour is a branch (or depot): " + c.groupList + "."
          : c.colorBy === "resource" ? "Each colour is one resource." : "All routes share the same colour; click a route to isolate it.";
        var h = [];
        h.push("<h3>Where this plan comes from</h3>");
        if (c.sim) h.push('<p class="note"><b>This plan comes from the local simulator, not the Nomadia API.</b> It is used to check the display and the data exchange without a key or credits. It does not look for the best solution, so do not judge the engine by this page.</p>');
        else h.push("<p>The request" + (c.payloadUrl ? ' (<a href="' + c.payloadUrl + '" target="_blank" rel="noopener">see the JSON file sent</a>)' : "") +
          " was sent to the Nomadia Scheduler API, on the test environment" + (c.computedAt ? ", on " + c.computedAt : "") +
          ". Everything you see (who does what, in which order, at what time) is the API's response, untouched. The customers, addresses and " + c.R + " are fictitious but realistic.</p>");
        h.push("<p>Input: " + c.nRes + " " + c.R + " with their working hours and skills, and " + c.nJobs + " " + c.J +
          " with their duration, time window and priority" + (c.goal ? ", plus one goal: " + c.goal.toLowerCase() : "") + ". Output: the routes and, for every job that could not be placed, the reason why.</p>");
        h.push("<h3>Do I need an API key to view this?</h3>");
        h.push('<p class="ok">No. This page is free to view and needs no key or account.</p>');
        h.push("<p>A key is only needed to compute <i>your</i> plans with <i>your</i> data. It is the test environment key, created on the " +
          '<a href="https://scheduler-api-test.nomadia-app.com/dashboard/cles-api" target="_blank" rel="noopener">Nomadia key portal</a>. ' +
          "If the map shows “API KEY REQUIRED”, that is not Nomadia: your browser is showing an old version of the page. Reload it (Ctrl + Shift + R, or Cmd + Shift + R on a Mac).</p>");
        h.push("<h3>The map</h3><ul><li>" + groupTxt + "</li>" +
          "<li>White circle with a coloured outline: upcoming job. Solid circle: completed job. Red outline: late arrival. Grey dashed circle: a job the API could not place.</li>" +
          "<li>Dark square: starting point (branch, depot, hub). Small vehicle: a resource, at the time shown at the bottom; it points the way it is driving, and a ring pulses around it while the resource is on a job.</li>" +
          (c.roads ? (c.roadsBy === "nextbillion"
            ? "<li><b>Who computes what.</b> The plan (who does what, in which order, at what time) is computed by the Nomadia API, with its own travel times, which depend on the time of day: the times and distances shown are its own. The road lines are drawn by NextBillion, with typical traffic at each route's departure time (same weekday, same time).</li>"
            : "<li><b>Who computes what.</b> The plan (who does what, in which order, at what time) is computed by the Nomadia API, with its own travel times, which depend on the time of day: the times and distances shown are its own. The road lines come from OSRM (OpenStreetMap), <b>without traffic</b>: they show the likely path, not congestion.</li>")
                   : "<li>Lines join the stops in order, as straight lines: they are not the road route. Times and distances, however, come from the API.</li>") +
          "<li>Click a route (or its name on the left) to isolate it; click again to see everything. The branch chips show or hide a branch.</li></ul>");
        h.push("<h3>The timeline at the bottom</h3><ul><li>▶ replays the day, at three speeds. You can also drag the cursor or press Space.</li>" +
          "<li>The curve shows how many " + c.R + " are on a job at any moment; the amber part is the time already elapsed.</li>" +
          (c.multiDay ? "<li>Over several days, nights are skipped: the replay jumps straight to the next morning.</li>" : "") + "</ul>");
        h.push("<h3>The Schedule tab</h3><ul><li>One row per resource, with time running from left to right. Grey background: working hours.</li>" +
          "<li>Coloured block: a job (hover over it for details). Dark left edge: priority job. White block with a red outline: late arrival.</li>" +
          "<li>Thin line: travel. Hatching: break. Vertical amber line: the time shown on the timeline.</li></ul>");
        h.push("<h3>The Analysis tab</h3><ul><li>Activity throughout the day, punctuality, reasons why jobs were not placed, and each resource's workload (on site and travelling).</li>" +
          "<li>“Show figures per resource” opens the full table; click a column heading to sort it.</li></ul>");
        h.push("<h3>The key figures on the left</h3><dl>" +
          "<dt>Scheduled</dt><dd>Jobs placed on a route, out of all jobs requested.</dd>" +
          "<dt>Used</dt><dd>Resources with at least one job, out of all those available.</dd>" +
          "<dt>km</dt><dd>Total travel distance, computed by the API.</dd>" +
          "<dt>Hours</dt><dd>Travel time, compared with time spent at customers' premises.</dd>" +
          "<dt>Late</dt><dd>Jobs that start after the latest time promised to the customer.</dd>" +
          "<dt>Credits</dt><dd>What the call cost on the test account: 5 + resources × scheduled jobs" + (c.credits != null ? " (here, " + c.credits + ")" : "") + ". Errors cost nothing, and neither does viewing this page.</dd></dl>");
        h.push("<h3>Why are some jobs unscheduled?</h3>");
        h.push(c.un > 0 ? "<p>Here, " + c.unTxt + " out of " + c.submitted + ". The API gives the reason for each one (Analysis tab). Most often: not enough time in the day, every qualified resource is already fully booked, or nobody has the required skill. This is not a failure: it tells you whether you need more " + c.R + ", wider time windows or a different split.</p>"
          : "<p>Here, every requested job found a place.</p>");
        h.push("<h3>Try it with your own data</h3><p>The <a href=\"https://github.com/bicher20/FSM-API-Copilote\" target=\"_blank\" rel=\"noopener\">integration copilot</a> turns an Excel or CSV file (jobs and technicians) into a valid request, shows the cost before the call, then draws the plan just like this one. Contact: Marouane Bicher, " + contactHtml() + ".</p>");
        return h.join("");
      }
    }
    /* i18n:end */
  };
  var LANG = (function () {
    var q = /[?&]lang=([a-z]{2})\b/i.exec(location.search), h = (document.documentElement.getAttribute("lang") || "").slice(0, 2).toLowerCase();
    if (q && I18N[q[1].toLowerCase()]) return q[1].toLowerCase();
    return I18N[h] ? h : "fr";
  })();
  /* en-GB : horloge sur 24 h comme la frise, séparateur de milliers « , », dates en toutes lettres (« Mon 7 Dec ») sans
     l'ambiguïté jour/mois du 07/12 pour un lecteur américain. */
  var LOCALE = LANG === "en" ? "en-GB" : "fr-FR";
  var TX = I18N[LANG];
  function t(k) {
    var v = TX[k] != null ? TX[k] : I18N.fr[k];
    return typeof v === "function" ? v.apply(null, Array.prototype.slice.call(arguments, 1)) : v;
  }
  var NF = new Intl.NumberFormat(LOCALE);
  var NF1 = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 1 });
  var C = { ink: "#14213d", ink2: "#4a5568", ink3: "#7a8699", line: "#d8dee6", late: "#c62828", good: "#0a8a1f",
            warn: "#fbb315", un: "#6b7787", time: "#e08a00", travel: "#b8c1cc" };
  var $ = function (id) { return document.getElementById(id); };
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    if (attrs) for (var k in attrs) { if (k === "style") e.style.cssText = attrs[k]; else e.setAttribute(k, attrs[k]); }
    if (text != null) e.textContent = text;
    return e;
  }
  /* Contact : l'adresse mail vient des données (meta.contact.email, fournie à la construction par la variable
     NOMADIA_CONTACT_EMAIL), jamais du code ; sans elle, le téléphone seul. */
  function contactHtml() {
    var ct = (typeof D !== "undefined" && D && D.meta && D.meta.contact) || {};
    var phone = ct.phone || "+33 7 80 90 16 25";
    return ct.email ? '<a href="mailto:' + esc(ct.email) + '">' + esc(ct.email) + "</a>, " + esc(phone) : esc(phone);
  }
  function hhmm(t) { var m = ((Math.round(t) % 1440) + 1440) % 1440; return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  /* pluriel : « 0 arrivée » en français, « 0 late arrivals » en anglais */
  function word(key, n) { var w = t(key); return (LANG === "fr" ? n > 1 : n !== 1) ? w[1] : w[0]; }
  function plural(n, key) { return NF.format(n) + " " + word(key, n); }

  /* Textes statiques de viewer.html (data-i18n = texte, data-i18n-aria = aria-label), appliqués dès le chargement. */
  function applyStatic() {
    document.documentElement.lang = LANG;
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n]"), function (n) { n.textContent = t(n.getAttribute("data-i18n")); });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-aria]"), function (n) { n.setAttribute("aria-label", t(n.getAttribute("data-i18n-aria"))); });
    document.documentElement.removeAttribute("data-i18n-pending");
  }
  applyStatic();

  /* ---------- données du modèle traduites (le modèle reste en français : repli propre sur les anciens JSON) ---------- */
  var FR_GOALS = { "Réduire les trajets": "minimize_travel", "Utiliser le moins de ressources": "minimize_resources",
                   "Arriver à l'heure": "maximize_on_time_starts", "Équilibrer la charge": "balance_workload" };
  var FR_DAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];
  var EN_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  var EN_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function tr() { return (D.meta.i18n && D.meta.i18n[LANG]) || {}; }
  function metaText(f) { var x = tr(); return x[f] != null ? x[f] : D.meta[f]; }
  function units() { var x = tr(); return x.units || (LANG === "fr" ? D.meta.units : null) || {}; }
  function goalText() {
    var m = D.meta; if (!m.goal) return "";
    if (LANG === "fr") return m.goal;
    var code = m.goal_code || FR_GOALS[m.goal] || m.goal;
    return TX.goals[code] || m.goal;
  }
  function reasonText(u) { return (LANG !== "fr" && u.code && TX.reasons[u.code]) || u.reason; }
  function prioText(p) { return (TX.prio && TX.prio[p]) || p; }
  function dayText(d) {
    if (!d) return "";
    if (LANG === "fr") return d.label;
    if (d.date) {
      var p = d.date.split("-");
      return new Intl.DateTimeFormat(LOCALE, { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(Date.UTC(+p[0], +p[1] - 1, +p[2])));
    }
    var m = /^(\S+)\s+(\d{1,2})\/(\d{1,2})$/.exec(d.label || "");
    if (!m) return d.label;
    var i = FR_DAYS.indexOf(m[1]);
    return (i >= 0 ? EN_DAYS[i] + " " : "") + (+m[2]) + " " + EN_MONTHS[(+m[3] - 1) % 12];
  }
  function dateText(s) {  /* computed_at : « 07/12/2026 » dans le modèle */
    var m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s || "");
    if (LANG === "fr" || !m) return s;
    return new Intl.DateTimeFormat(LOCALE, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(Date.UTC(+m[3], +m[2] - 1, +m[1])));
  }

  var D, S = { t: 0, playing: false, speed: 24, sel: null, hidden: {}, tab: "map" };
  var segs = [], segTotal = 0;

  /* ---------- temps : on ne déroule que les plages travaillées (les nuits sont sautées) ---------- */
  function buildSegments() {
    var byDay = {};
    D.resources.forEach(function (r) {
      r.shifts.forEach(function (s) {
        var d = Math.floor(s[0] / 1440);
        var b = byDay[d] || (byDay[d] = [Infinity, -Infinity]);
        b[0] = Math.min(b[0], s[0]); b[1] = Math.max(b[1], s[1]);
      });
    });
    var keys = Object.keys(byDay).map(Number).sort(function (a, b) { return a - b; });
    if (!keys.length) keys = [0], byDay[0] = D.horizon.slice();
    segs = keys.map(function (d) {
      var a = Math.floor((byDay[d][0] - 15) / 30) * 30, b = Math.ceil((byDay[d][1] + 15) / 30) * 30;
      return { day: d, a: a, b: b };
    });
    var acc = 0;
    segs.forEach(function (s) { s.off = acc; acc += s.b - s.a; });
    segTotal = acc;
  }
  function timeToPos(t) {
    for (var i = 0; i < segs.length; i++) {
      var s = segs[i];
      if (t < s.a) return s.off / segTotal;
      if (t <= s.b) return (s.off + t - s.a) / segTotal;
    }
    return 1;
  }
  function posToTime(p) {
    var x = p * segTotal;
    for (var i = 0; i < segs.length; i++) { var s = segs[i]; if (x <= s.off + (s.b - s.a)) return s.a + (x - s.off); }
    return segs[segs.length - 1].b;
  }
  function dayLabel(t) { return dayText(D.days[Math.floor(t / 1440)]); }

  /* ---------- état d'une ressource à l'instant t ---------- */
  function where(r, t) {
    var st = r.steps, last = r.depot;
    for (var i = 0; i < st.length; i++) {
      var s = st[i];
      if (t < s[1]) return { p: last, mode: "idle" };
      if (t <= s[2]) {
        if (s[0] === "t" && s[3] && s[4]) {
          var k = s[2] > s[1] ? (t - s[1]) / (s[2] - s[1]) : 1;
          var g = roadOf(r, s[3], s[4]);
          if (g) return alongRoad(g, k);
          return { p: [s[3][0] + (s[4][0] - s[3][0]) * k, s[3][1] + (s[4][1] - s[3][1]) * k], mode: "travel", h: heading(s[3], s[4]) };
        }
        return { p: s[3] || last, mode: s[0] === "v" ? "visit" : s[0] === "b" ? "break" : "travel", job: s[4] };
      }
      last = (s[0] === "t" ? s[4] : s[3]) || last;
    }
    return { p: r.path.length ? r.path[r.path.length - 1] : last, mode: "idle" };
  }
  /* ---------- tracés routiers (r.roads, ajoutés par le site de démo) : la carte suit les routes ---------- */
  function rkey(a, b) { return a[0] + "," + a[1] + ">" + b[0] + "," + b[1]; }
  function roadOf(r, a, b) {
    var g = r.roads && r.roads[rkey(a, b)];
    if (!g || g.length < 2) return null;
    if (!g.cum) {  // longueurs cumulées, calculées une fois
      var c = [0], cl = Math.cos(g[0][0] * Math.PI / 180);
      for (var i = 1; i < g.length; i++) c.push(c[i - 1] + Math.hypot((g[i][1] - g[i - 1][1]) * cl, g[i][0] - g[i - 1][0]));
      g.cum = c;
    }
    return g;
  }
  function alongRoad(g, k) {
    var len = g.cum[g.cum.length - 1] * Math.max(0, Math.min(1, k)), i = 1;
    while (i < g.length - 1 && g.cum[i] < len) i++;
    var seg = g.cum[i] - g.cum[i - 1], f = seg > 0 ? (len - g.cum[i - 1]) / seg : 1;
    return { p: [g[i - 1][0] + (g[i][0] - g[i - 1][0]) * f, g[i - 1][1] + (g[i][1] - g[i - 1][1]) * f], mode: "travel", h: heading(g[i - 1], g[i]) };
  }
  /* ce qui est dessiné pour une tournée : les routes si elles existent, sinon les arrêts reliés en ligne droite */
  function drawnLine(r) {
    if (!r.roads) return r.path;
    var out = [], st = r.steps;
    for (var i = 0; i < st.length; i++) {
      var s = st[i];
      if (s[0] !== "t" || !s[3] || !s[4] || (s[3][0] === s[4][0] && s[3][1] === s[4][1])) continue;
      var g = r.roads[rkey(s[3], s[4])] || [s[3], s[4]];
      for (var j = 0; j < g.length; j++) out.push([g[j][0], g[j][1]]);
    }
    return out.length > 1 ? out : r.path;
  }

  /* cap en degrés (0 = nord, sens horaire), pour orienter le véhicule sur la carte */
  function heading(a, b) {
    var dx = (b[1] - a[1]) * Math.cos(a[0] * Math.PI / 180), dy = b[0] - a[0];
    return (dx || dy) ? Math.atan2(dx, dy) * 180 / Math.PI : null;
  }

  /* ---------- petits véhicules vus du dessus (camionnette pour la livraison, voiture sinon), pointant vers le nord ---------- */
  var VAN_RE = /camion|camionnette|livreur|chauffeur|van|truck|driver|courier/i;
  function vehicleSvg(kind) {
    var glass = 'fill="#e3ecf7"', dark = 'fill="rgba(20,33,61,.22)"';
    if (kind === "van") return '<svg class="car" viewBox="0 0 24 24" aria-hidden="true">' +
      '<ellipse cx="12.6" cy="13" rx="6.4" ry="10.4" fill="rgba(20,33,61,.25)"/>' +
      '<rect x="6.5" y="1.6" width="11" height="20.8" rx="2.6" fill="var(--c)" stroke="#fff" stroke-width="1.3"/>' +
      '<rect x="7.9" y="4.2" width="8.2" height="3.4" rx="1" ' + glass + '/>' +
      '<rect x="7.4" y="8.6" width="9.2" height="12.4" rx="1" ' + dark + '/>' +
      '<rect x="11.4" y="9.4" width="1.2" height="10.8" fill="rgba(255,255,255,.55)"/>' +
      '<rect x="7.6" y="1.9" width="2.2" height="1.1" rx=".5" fill="#ffe08a"/><rect x="14.2" y="1.9" width="2.2" height="1.1" rx=".5" fill="#ffe08a"/></svg>';
    return '<svg class="car" viewBox="0 0 24 24" aria-hidden="true">' +
      '<ellipse cx="12.5" cy="12.8" rx="5.6" ry="9.4" fill="rgba(20,33,61,.25)"/>' +
      '<rect x="7" y="3" width="10" height="18" rx="4.2" fill="var(--c)" stroke="#fff" stroke-width="1.3"/>' +
      '<path d="M8.6 7.6 Q12 6.2 15.4 7.6 L14.8 10.2 H9.2 Z" ' + glass + '/>' +
      '<rect x="9" y="10.4" width="6" height="5" rx="1" ' + dark + '/>' +
      '<path d="M9.2 15.8 H14.8 L15.2 17.8 Q12 18.8 8.8 17.8 Z" ' + glass + ' opacity=".8"/>' +
      '<rect x="8" y="3.4" width="2" height="1.1" rx=".5" fill="#ffe08a"/><rect x="14" y="3.4" width="2" height="1.1" rx=".5" fill="#ffe08a"/></svg>';
  }
  /* couleur du véhicule : celle de sa tournée ; si toutes les tournées partagent la même couleur, une teinte par véhicule */
  function vehicleColor(r, i) {
    return D.color_by === "none" ? "hsl(" + Math.round((i * 137.508) % 360) + ",62%,44%)" : r.color;
  }

  function activityAt(t) {
    var n = 0;
    D.resources.forEach(function (r) {
      for (var i = 0; i < r.steps.length; i++) { var s = r.steps[i]; if (s[0] === "v" && s[1] <= t && t < s[2]) { n++; break; } }
    });
    return n;
  }

  /* ---------- en-tête, indicateurs, listes ---------- */
  function langSwitch() {
    var nav = $("lang-switch"); if (!nav) return;
    nav.innerHTML = "";
    var alt = nav.getAttribute("data-alt"), altLang = nav.getAttribute("data-alt-lang");
    ["fr", "en"].forEach(function (l, i) {
      if (i) nav.appendChild(el("span", { class: "sep", "aria-hidden": "true" }, "|"));
      if (l === LANG) { nav.appendChild(el("span", { "aria-current": "true", lang: l }, l.toUpperCase())); return; }
      var a = el("a", { lang: l, hreflang: l, title: l === "en" ? "English" : "Français" }, l.toUpperCase());
      var target = function () {
        var u;
        if (alt && altLang === l) u = new URL(alt, location.href);
        else { u = new URL(location.href); u.searchParams.set("lang", l); }
        u.hash = S.tab !== "map" ? S.tab : "";
        return u.href;
      };
      a.href = target();
      a.addEventListener("click", function () { a.href = target(); });  /* garde l'onglet ouvert */
      a.addEventListener("focus", function () { a.href = target(); });
      nav.appendChild(a);
    });
  }
  function header() {
    var m = D.meta, v = m.volumetry || {}, u = units();
    var f = $("facts");
    [[NF.format(v.resources), u.resources || word("resource", v.resources)],
     [NF.format(v.jobs), u.jobs || word("job", v.jobs)],
     [v.days > 1 ? NF.format(v.days) : NF.format(1), word("day", v.days || 1)]].forEach(function (x) {
      var s = el("span"); s.appendChild(el("b", null, x[0])); s.appendChild(document.createTextNode(" " + x[1])); f.appendChild(s);
    });
    var goal = goalText(), place = metaText("place"), desc = metaText("desc");
    if (goal) f.appendChild(el("span", null, t("goal") + goal));
    if (place) f.appendChild(el("span", null, place));
    if (m.payload_url) { var a = el("a", { href: m.payload_url, target: "_blank", rel: "noopener" }, t("payload")); var sp = el("span"); sp.appendChild(a); f.appendChild(sp); }
    if (desc) { $("desc").textContent = desc; $("desc").hidden = false; }
    var src = $("source");
    src.appendChild(el("span", { class: "dot" }));
    if (m.source === "sandbox") { src.classList.add("sim"); src.appendChild(document.createTextNode(t("src_sim"))); }
    else src.appendChild(document.createTextNode(t("src_api", m.computed_at ? dateText(m.computed_at) : "")));
  }
  function countUp(node, value, fmt) {
    if (REDUCED || !isFinite(value)) { node.textContent = fmt(value); return; }
    var t0 = performance.now(), dur = 900;
    (function step(now) {
      var k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      node.textContent = fmt(value * e);
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }
  function kpis() {
    var k = D.kpis, box = $("kpis");
    var pct = k.submitted ? Math.round(100 * k.allocated / k.submitted) : 0;
    var items = [
      { v: k.allocated, f: function (x) { return NF.format(Math.round(x)); }, sub: " / " + NF.format(k.submitted), l: t("k_alloc", pct), d: t("k_alloc_d") },
      { v: k.used, f: function (x) { return NF.format(Math.round(x)); }, sub: " / " + NF.format(k.resources), l: t("k_used"), d: t("k_used_d") },
      { v: k.km, f: function (x) { return NF.format(Math.round(x)); }, sub: " km", l: t("k_km"), d: t("k_km_d") },
      { v: k.travel_h, f: function (x) { return NF1.format(x); }, sub: " h", l: t("k_travel", NF1.format(k.work_h)), d: t("k_travel_d") },
      { v: k.late, f: function (x) { return NF.format(Math.round(x)); }, sub: "", l: word("k_late", k.late), alert: k.late > 0, d: t("k_late_d") },
      { v: k.credits, f: function (x) { return x == null ? "–" : NF.format(Math.round(x)); }, sub: "", l: k.plan === "sandbox" ? t("k_cred_sim") : t("k_cred"), d: t("k_cred_d") }
    ];
    items.forEach(function (it) {
      var d = el("div", { class: "kpi" + (it.alert ? " alert" : ""), title: it.d });
      var dd = el("dd"), num = el("span");
      dd.appendChild(num); if (it.sub) dd.appendChild(el("small", null, it.sub));
      d.appendChild(dd); d.appendChild(el("dt", null, it.l)); box.appendChild(d);
      if (it.v == null) num.textContent = "–"; else countUp(num, it.v, it.f);
    });
  }
  function groupsUI() {
    var wrap = $("groups-wrap");
    if (D.color_by !== "group") { wrap.hidden = true; return; }
    $("groups-title").textContent = units().groups || t("groups");
    D.groups.forEach(function (g) {
      var n = D.resources.filter(function (r) { return r.group === g.id; }).length;
      var b = el("button", { class: "chip", "aria-pressed": "true", style: "--c:" + g.color, title: t("chip", g.label) });
      b.appendChild(el("i")); b.appendChild(document.createTextNode(g.label + " (" + n + ")"));
      b.addEventListener("click", function () {
        S.hidden[g.id] = !S.hidden[g.id];
        b.setAttribute("aria-pressed", S.hidden[g.id] ? "false" : "true");
        if (S.sel && S.hidden[resById[S.sel].group]) select(null);
        applyVisibility();
      });
      $("groups").appendChild(b);
    });
  }
  var resById = {}, resItems = {};
  function resList() {
    var ul = $("res-list"), maxW = 1;
    D.resources.forEach(function (r) { resById[r.id] = r; maxW = Math.max(maxW, r.work + r.travel); });
    D.resources.forEach(function (r) {
      var li = el("li", { class: r.jobs ? "" : "idle" });
      var b = el("button", { "aria-pressed": "false", style: "--c:" + r.color });
      b.appendChild(el("span", { class: "sw" }));
      b.appendChild(el("span", { class: "nm" }, r.id));
      b.appendChild(el("span", { class: "meta" }, r.jobs ? plural(r.jobs, "stop") + ", " + NF.format(Math.round(r.km)) + " km" + (r.late ? ", " + t("late_n", NF.format(r.late)) : "") : t("idle_res")));
      var bar = el("span", { class: "bar" }), fill = el("span", { style: "width:" + (100 * (r.work + r.travel) / maxW).toFixed(1) + "%" });
      bar.appendChild(fill); b.appendChild(bar);
      b.addEventListener("click", function () { select(S.sel === r.id ? null : r.id); });
      li.appendChild(b); ul.appendChild(li); resItems[r.id] = { li: li, b: b };
    });
  }

  /* ---------- carte ---------- */
  var map, routeLayers = {}, visitMarks = [], vehicles = {}, unMarks = [], depotMarks = [], canvasR;
  function visitStyle(v, state) {
    var c = v.r.color, late = v.s[5];
    var dim = (S.sel && S.sel !== v.r.id) ? 0.18 : 1;
    if (state === "now") return { radius: 7, color: "#fff", weight: 2, fillColor: late ? C.late : c, fillOpacity: dim, opacity: dim };
    if (state === "done") return { radius: 4.5, color: late ? C.late : "#fff", weight: late ? 2 : 1, fillColor: c, fillOpacity: dim, opacity: dim };
    return { radius: 4.5, color: late ? C.late : c, weight: late ? 2.2 : 1.6, fillColor: "#fff", fillOpacity: dim, opacity: dim };
  }
  function visitTip(s, rid, withDay) {
    return "<b>" + esc(s[4]) + "</b><br>" + esc(rid) + ", " + (withDay ? t("span_day", dayLabel(s[1]), hhmm(s[1]), hhmm(s[2])) : t("span", hhmm(s[1]), hhmm(s[2]))) +
      (s[7] != null ? "<br>" + t("window", hhmm(s[7]), hhmm(s[8] != null ? s[8] : s[7])) : "") +
      (s[6] && s[6] !== "normal" ? "<br>" + t("priority") + esc(prioText(s[6])) : "");
  }
  function buildMap() {
    canvasR = L.canvas({ padding: 0.3 });
    map = L.map("map", { zoomControl: true, preferCanvas: false, attributionControl: true, zoomSnap: 0.25 });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, className: "basemap",
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">' + esc(t("osm")) + "</a>"
    }).addTo(map);
    var bounds = L.latLngBounds([]);
    D.resources.forEach(function (r) {
      if (r.path.length > 1) {
        var pl = L.polyline(drawnLine(r), { color: r.color, weight: 2.5, opacity: 0.85, className: "route-path", interactive: true });
        pl.bindTooltip(function () { return "<b>" + esc(r.id) + "</b><br>" + plural(r.jobs, "stop") + ", " + NF.format(Math.round(r.km)) + " km"; }, { sticky: true });
        pl.on("click", function () { select(S.sel === r.id ? null : r.id); });
        pl.addTo(map); routeLayers[r.id] = pl;
        r.path.forEach(function (p) { bounds.extend(p); });
      }
      r.steps.forEach(function (s) {
        if (s[0] !== "v" || !s[3]) return;
        var v = { r: r, s: s, state: "" };
        v.m = L.circleMarker(s[3], Object.assign({ renderer: canvasR }, visitStyle(v, "todo")));
        v.m.bindTooltip(function () {
          return visitTip(s, r.id, true) + (s[5] ? '<br><b style="color:#ff9b9b">' + t("late_arrival") + "</b>" : "");
        });
        v.m.addTo(map); visitMarks.push(v); bounds.extend(s[3]);
      });
    });
    D.unallocated.forEach(function (u) {
      if (!u.p) return;
      var m = L.circleMarker(u.p, { renderer: canvasR, radius: 4.5, color: C.un, weight: 1.6, dashArray: "2 2", fillColor: "#fff", fillOpacity: 1 });
      m.bindTooltip("<b>" + esc(u.job) + "</b><br>" + t("unscheduled") + esc(reasonText(u)));
      m.addTo(map); unMarks.push(m); bounds.extend(u.p);
    });
    var seen = {}, nDepots = {};
    D.resources.forEach(function (r) { if (r.depot) nDepots[r.depot.join(",")] = 1; });
    var showDepots = Object.keys(nDepots).length <= 12;
    D.resources.forEach(function (r) {
      if (!r.depot || !showDepots) return;
      var key = r.depot.join(",");
      if (seen[key]) return; seen[key] = 1;
      var g = D.groups.filter(function (x) { return x.id === r.group; })[0];
      var mk = L.marker(r.depot, { icon: L.divIcon({ className: "", html: '<span class="depot" style="--c:' + r.color + '"></span>', iconSize: [14, 14] }), keyboard: false, zIndexOffset: 500 });
      if (D.color_by === "group" && g) mk.bindTooltip("<b>" + esc(g.label) + "</b><br>" + t("depot"));
      mk.addTo(map); depotMarks.push({ m: mk, group: r.group }); bounds.extend(r.depot);
    });
    var kind = VAN_RE.test(((D.meta.units || {}).resources || "") + " " + ((((D.meta.i18n || {}).en || {}).units || {}).resources || "")) ? "van" : "car";
    D.resources.forEach(function (r, i) {
      if (!r.jobs) return;
      var mk = L.marker(r.depot || r.path[0], { icon: L.divIcon({ className: "", html: '<span class="veh" style="--c:' + vehicleColor(r, i) + '">' + vehicleSvg(kind) + "</span>", iconSize: [34, 34] }), keyboard: false, zIndexOffset: 1000 });
      mk.bindTooltip(function () { var w = where(r, S.t); return "<b>" + esc(r.id) + "</b><br>" + TX.mode[w.mode] + (w.mode === "visit" && w.job ? " (" + esc(w.job) + ")" : ""); });
      mk.on("click", function () { select(S.sel === r.id ? null : r.id); });
      mk.addTo(map); vehicles[r.id] = { m: mk, r: r, mode: "", h: null };
    });
    var fit = function () { if (bounds.isValid()) map.fitBounds(bounds, { padding: [28, 28] }); else map.setView([46.6, 2.4], 6); };
    fit(); setTimeout(function () { map.invalidateSize(); fit(); }, 60);
    drawRoutes();
  }
  function drawRoutes() {
    if (REDUCED) return;
    var ids = Object.keys(routeLayers), stagger = Math.min(40, 1400 / Math.max(1, ids.length));
    ids.forEach(function (id, i) {
      var p = routeLayers[id]._path; if (!p || !p.getTotalLength) return;
      var len = p.getTotalLength();
      p.style.strokeDasharray = len + " " + len; p.style.strokeDashoffset = len;
      p.getBoundingClientRect();
      p.style.transition = "stroke-dashoffset 1.6s cubic-bezier(.4,0,.2,1) " + (i * stagger) + "ms";
      p.style.strokeDashoffset = "0";
      setTimeout(function () { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; p.style.transition = ""; }, 1700 + i * stagger);
    });
    map.once("zoomstart", function () { ids.forEach(function (id) { var p = routeLayers[id]._path; if (p) { p.style.strokeDasharray = ""; p.style.strokeDashoffset = ""; p.style.transition = ""; } }); });
  }
  function visible(r) { return !S.hidden[r.group]; }
  function applyVisibility() {
    D.resources.forEach(function (r) {
      var on = visible(r);
      if (routeLayers[r.id]) { if (on) routeLayers[r.id].addTo(map); else routeLayers[r.id].remove(); }
      if (vehicles[r.id]) { if (on) vehicles[r.id].m.addTo(map); else vehicles[r.id].m.remove(); }
      resItems[r.id].li.hidden = !on;
    });
    visitMarks.forEach(function (v) { if (visible(v.r)) v.m.addTo(map); else v.m.remove(); });
    depotMarks.forEach(function (d) { if (S.hidden[d.group]) d.m.remove(); else d.m.addTo(map); });
    if (ganttBuilt) ganttRows.forEach(function (g) { g.row.hidden = !visible(g.r); });
  }
  function select(id) {
    S.sel = id;
    Object.keys(resItems).forEach(function (k) { resItems[k].b.setAttribute("aria-pressed", k === id ? "true" : "false"); });
    Object.keys(routeLayers).forEach(function (k) {
      routeLayers[k].setStyle({ opacity: !id || k === id ? 0.85 : 0.1, weight: k === id ? 4 : 2.5 });
      if (k === id) routeLayers[k].bringToFront();
    });
    Object.keys(vehicles).forEach(function (k) {
      var n = vehicles[k].m.getElement(); if (n) n.firstChild.classList.toggle("dim", !!id && k !== id);
    });
    visitMarks.forEach(function (v) { v.state = ""; });
    updateMap(true);
    if (id && map && routeLayers[id]) map.fitBounds(routeLayers[id].getBounds(), { padding: [40, 40], maxZoom: 14 });
    if (ganttBuilt) ganttRows.forEach(function (g) { g.row.classList.toggle("sel", g.r.id === id); g.row.classList.toggle("dim", !!id && g.r.id !== id); });
    if (id && S.tab !== "map" && resItems[id]) resItems[id].b.scrollIntoView({ block: "nearest" });
  }
  function updateMap() {
    if (!map) return;
    var t = S.t;
    visitMarks.forEach(function (v) {
      var st = t >= v.s[2] ? "done" : t >= v.s[1] ? "now" : "todo";
      if (st !== v.state) { v.state = st; v.m.setStyle(visitStyle(v, st)); if (st === "now") v.m.bringToFront(); }
    });
    Object.keys(vehicles).forEach(function (k) {
      var V = vehicles[k], w = where(V.r, t);
      if (w.p) V.m.setLatLng(w.p);
      var n = V.m.getElement();
      if (w.mode !== V.mode) { V.mode = w.mode; if (n) n.firstChild.classList.toggle("on-visit", w.mode === "visit"); }
      if (w.h != null && n && (V.h == null || Math.abs(w.h - V.h) > 1)) {  // garde le dernier cap à l'arrêt
        V.h = w.h; var car = n.querySelector(".car"); if (car) car.style.transform = "rotate(" + w.h.toFixed(0) + "deg)";
      }
    });
  }

  /* ---------- frise de relecture ---------- */
  var actPts = [];
  function ribbon() {
    var n = 240, max = 1;
    for (var i = 0; i <= n; i++) { var t = posToTime(i / n), a = activityAt(t); actPts.push([i / n, a, t]); max = Math.max(max, a); }
    var d = "M0,100 " + actPts.map(function (p) { return "L" + (p[0] * 1000).toFixed(1) + "," + (100 - 92 * p[1] / max).toFixed(1); }).join(" ") + " L1000,100 Z";
    var svg = $("activity"); svg.setAttribute("viewBox", "0 0 1000 100");
    svg.innerHTML = '<defs><clipPath id="past"><rect id="past-rect" x="0" y="0" width="0" height="100"/></clipPath></defs>' +
      '<path d="' + d + '"/><path class="past" clip-path="url(#past)" d="' + d + '"/>';
    var ticks = $("ticks"), px = ticks.clientWidth || 800, perTick = segTotal / Math.max(1, px / 56);
    var step = [60, 120, 180, 240, 360, 720].filter(function (x) { return x >= perTick; })[0] || 720;
    segs.forEach(function (s, i) {
      if (segs.length > 1) { var dl = el("span", { class: "day", style: "left:" + (100 * s.off / segTotal) + "%" }, dayText(D.days[s.day])); ticks.appendChild(dl); }
      for (var t = Math.ceil(s.a / step) * step; t < s.b; t += step) {
        var x = 100 * (s.off + t - s.a) / segTotal;
        if (segs.length > 1 && (x - 100 * s.off / segTotal < 6 || 100 * (s.off + s.b - s.a) / segTotal - x < 3)) continue;
        ticks.appendChild(el("span", { style: "left:" + x + "%" }, LANG === "fr" ? hhmm(t).replace(":00", " h") : hhmm(t)));
      }
    });
    var scrub = $("scrub");
    scrub.addEventListener("input", function () { pause(); setTime(posToTime(scrub.value / 1000)); });
    $("play").addEventListener("click", function () { S.playing ? pause() : play(); });
    Array.prototype.forEach.call(document.querySelectorAll(".speed button"), function (b) {
      b.addEventListener("click", function () {
        S.speed = +b.dataset.speed;
        Array.prototype.forEach.call(document.querySelectorAll(".speed button"), function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      });
    });
    document.addEventListener("keydown", function (e) {
      if (e.target && /INPUT|BUTTON|TEXTAREA|SELECT/.test(e.target.tagName) && e.target.id !== "scrub") return;
      if (e.code === "Space") { e.preventDefault(); S.playing ? pause() : play(); }
    });
  }
  function setTime(t) {
    S.t = t;
    var p = timeToPos(t);
    $("scrub").value = Math.round(p * 1000);
    var r = $("past-rect"); if (r) r.setAttribute("width", (p * 1000).toFixed(1));
    $("clock-time").textContent = hhmm(t);
    $("clock-day").textContent = dayLabel(t);
    $("scrub").setAttribute("aria-valuetext", dayLabel(t) + " " + hhmm(t));
    updateMap();
    if (ganttBuilt) ganttNow();
  }
  var raf = 0, last = 0;
  function play() {
    if (timeToPos(S.t) >= 0.999) setTime(segs[0].a);
    S.playing = true; $("play").setAttribute("aria-label", t("pause"));
    $("play-icon").setAttribute("d", "M7 5h4v14H7zM13 5h4v14h-4z");
    last = performance.now(); raf = requestAnimationFrame(tick);
  }
  function pause() {
    S.playing = false; cancelAnimationFrame(raf);
    $("play").setAttribute("aria-label", t("play")); $("play-icon").setAttribute("d", "M8 5v14l11-7z");
  }
  function tick(now) {
    var dt = Math.min(0.1, (now - last) / 1000); last = now;
    var p = timeToPos(S.t), np = Math.min(1, p + S.speed * dt / segTotal);
    setTime(posToTime(np));
    if (np >= 1) { pause(); return; }
    raf = requestAnimationFrame(tick);
  }

  /* ---------- planning ---------- */
  var ganttBuilt = false, ganttRows = [], gW = 0, LAB = 132, nowLine;
  function gx(t) { return LAB + timeToPos(t) * gW; }
  function buildGantt() {
    ganttBuilt = true;
    var box = $("gantt");
    gW = Math.max(box.clientWidth - LAB - 16, segTotal * (segs.length > 1 ? 1.1 : 1.5));
    var grid = el("div", { class: "g-grid", style: "width:" + (LAB + gW + 8) + "px" });
    var head = el("div", { class: "g-head" }); head.appendChild(el("div", { class: "lab" }));
    segs.forEach(function (s) {
      if (segs.length > 1) head.appendChild(el("div", { class: "g-day", style: "left:" + gx(s.a) + "px" }, dayText(D.days[s.day])));
      for (var t0 = Math.ceil(s.a / 60) * 60; t0 < s.b; t0 += 60) head.appendChild(el("div", { class: "g-tick", style: "left:" + gx(t0) + "px" }, t("tick", hhmm(t0).slice(0, 2))));
    });
    grid.appendChild(head);
    D.resources.forEach(function (r) {
      var row = el("div", { class: "g-row", style: "--c:" + r.color });
      var lab = el("div", { class: "lab", tabindex: "0", role: "button", "aria-label": t("isolate", r.id) });
      lab.appendChild(el("i")); lab.appendChild(document.createTextNode(r.id));
      lab.addEventListener("click", function () { select(S.sel === r.id ? null : r.id); });
      lab.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(S.sel === r.id ? null : r.id); } });
      row.appendChild(lab);
      var frag = document.createDocumentFragment();
      r.shifts.forEach(function (s) { frag.appendChild(el("div", { class: "g-shift", style: "left:" + gx(s[0]) + "px;width:" + Math.max(1, gx(s[1]) - gx(s[0])) + "px" })); });
      r.steps.forEach(function (s, i) {
        var x = gx(s[1]), w = Math.max(s[0] === "v" ? 2 : 1, gx(s[2]) - x);
        var cls = s[0] === "v" ? "g-visit" + (s[5] ? " late" : "") + (s[6] && s[6] !== "normal" && s[6] !== "low" ? " prio" : "") : s[0] === "t" ? "g-travel" : "g-break";
        frag.appendChild(el("div", { class: cls, style: "left:" + x + "px;width:" + w + "px", "data-r": r.id, "data-i": i }));
      });
      row.appendChild(frag);
      grid.appendChild(row); ganttRows.push({ row: row, r: r });
    });
    nowLine = el("div", { class: "g-now" }); grid.appendChild(nowLine);
    box.appendChild(grid);
    grid.addEventListener("mousemove", ganttTip); grid.addEventListener("mouseleave", hideTip);
    applyVisibility(); select(S.sel); ganttNow();
    var x = gx(S.t) - box.clientWidth / 2; box.scrollLeft = Math.max(0, x);
  }
  function ganttNow() { if (nowLine) nowLine.style.left = gx(S.t) + "px"; }
  var tip;
  function ganttTip(e) {
    var tg = e.target, r = tg.dataset && tg.dataset.r;
    if (!r) return hideTip();
    var s = resById[r].steps[+tg.dataset.i], html;
    if (s[0] === "v") html = visitTip(s, r, false) + (s[5] ? '<br><span class="late">' + t("late_arrival") + "</span>" : "");
    else if (s[0] === "t") html = "<b>" + t("travel") + "</b><br>" + esc(r) + ", " + t("span", hhmm(s[1]), hhmm(s[2])) + " (" + NF.format(Math.round(s[2] - s[1])) + t("min") + ")";
    else html = "<b>" + t("brk") + "</b><br>" + esc(r) + ", " + t("span", hhmm(s[1]), hhmm(s[2]));
    tip.innerHTML = html; tip.hidden = false;
    var x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 8), y = e.clientY + 16;
    if (y + tip.offsetHeight > window.innerHeight - 8) y = e.clientY - tip.offsetHeight - 12;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function hideTip() { if (tip) tip.hidden = true; }

  /* ---------- analyse ---------- */
  var statsBuilt = false;
  var valueLabels = {
    id: "valueLabels",
    afterDatasetsDraw: function (chart, args, opts) {
      if (!opts || !opts.enabled) return;
      var ctx = chart.ctx; ctx.save(); ctx.font = "600 12px 'IBM Plex Sans', sans-serif"; ctx.fillStyle = C.ink; ctx.textBaseline = "middle";
      chart.getDatasetMeta(0).data.forEach(function (bar, i) {
        var v = chart.data.datasets[0].data[i]; if (v == null) return;
        ctx.fillText(NF.format(v) + (opts.suffix ? opts.suffix(i, v) : ""), bar.x + 6, bar.y);
      });
      ctx.restore();
    }
  };
  function wrapLabel(s) {
    var out = [], line = "";
    String(s).split(" ").forEach(function (w) { if ((line + " " + w).trim().length > 24 && line) { out.push(line); line = w; } else line = (line + " " + w).trim(); });
    if (line) out.push(line);
    return out.length > 1 ? out : s;
  }
  function buildStats() {
    statsBuilt = true;
    if (!window.Chart) return;
    Chart.defaults.font.family = "'IBM Plex Sans', system-ui, sans-serif";
    Chart.defaults.font.size = 12;
    Chart.defaults.color = C.ink2;
    Chart.defaults.locale = LOCALE;
    Chart.defaults.animation = REDUCED ? false : { duration: 1100, easing: "easeOutQuart" };
    var grid = { color: "#eef1f5" }, k = D.kpis;
    var tipCfg = { backgroundColor: C.ink, padding: 10, cornerRadius: 8, titleFont: { weight: "600" }, displayColors: false };

    var pts = [];
    segs.forEach(function (s) { for (var x = s.a; x <= s.b; x += 10) pts.push({ t: x, n: activityAt(x) }); });
    new Chart($("c-activity"), {
      type: "line",
      data: { labels: pts.map(function (p) { return (segs.length > 1 ? dayLabel(p.t).split(" ")[0] + " " : "") + hhmm(p.t); }),
              datasets: [{ label: t("ds_activity"), data: pts.map(function (p) { return p.n; }), borderColor: C.ink, borderWidth: 2,
                           backgroundColor: "rgba(20,33,61,.10)", fill: true, pointRadius: 0, pointHoverRadius: 4, tension: 0.25 }] },
      options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
                 plugins: { legend: { display: false }, tooltip: Object.assign({}, tipCfg, { callbacks: { label: function (c) { return plural(c.parsed.y, "on_job"); } } }) },
                 scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 12, maxRotation: 0 } }, y: { beginAtZero: true, grid: grid, ticks: { precision: 0 } } } }
    });

    var onTime = k.allocated - (k.late || 0), un = k.submitted - k.allocated;
    new Chart($("c-punct"), {
      type: "bar",
      data: { labels: [t("on_time"), t("late"), t("unsched")],
              datasets: [{ data: [onTime, k.late || 0, un], backgroundColor: [C.good, C.late, C.un], borderRadius: 4, barThickness: 22 }] },
      options: { indexAxis: "y", maintainAspectRatio: false, layout: { padding: { right: 96 } },
                 plugins: { legend: { display: false }, tooltip: tipCfg,
                            valueLabels: { enabled: true, suffix: function (i, v) { return t("pct", k.submitted ? Math.round(100 * v / k.submitted) : 0); } } },
                 scales: { x: { beginAtZero: true, grid: grid, ticks: { precision: 0 } }, y: { grid: { display: false }, ticks: { color: C.ink, font: { weight: "500" } } } } },
      plugins: [valueLabels]
    });

    var reasons = {};
    D.unallocated.forEach(function (u) { var r = reasonText(u); reasons[r] = (reasons[r] || 0) + 1; });
    var rk = Object.keys(reasons).sort(function (a, b) { return reasons[b] - reasons[a]; });
    if (!rk.length) {
      var fig = $("fig-reasons"); fig.querySelector(".cbox").remove();
      fig.appendChild(el("p", { style: "margin:24px 0;color:" + C.ink2 }, t("all_placed")));
    } else {
      new Chart($("c-reasons"), {
        type: "bar",
        data: { labels: rk.map(wrapLabel), datasets: [{ data: rk.map(function (x) { return reasons[x]; }), backgroundColor: C.un, borderRadius: 4, barThickness: 18 }] },
        options: { indexAxis: "y", maintainAspectRatio: false, layout: { padding: { right: 40 } },
                   plugins: { legend: { display: false }, tooltip: tipCfg, valueLabels: { enabled: true } },
                   scales: { x: { beginAtZero: true, grid: grid, ticks: { precision: 0 } }, y: { grid: { display: false }, ticks: { color: C.ink } } } },
        plugins: [valueLabels]
      });
    }

    var rs = D.resources.slice().sort(function (a, b) { return (b.work + b.travel) - (a.work + a.travel); });
    $("load-box").style.height = Math.max(200, rs.length * 18 + 60) + "px";
    new Chart($("c-load"), {
      type: "bar",
      data: { labels: rs.map(function (r) { return r.id; }),
              datasets: [{ label: t("on_site"), data: rs.map(function (r) { return +(r.work / 60).toFixed(2); }), backgroundColor: rs.map(function (r) { return r.color; }), borderRadius: 0, barPercentage: 0.8 },
                         { label: t("travel"), data: rs.map(function (r) { return +(r.travel / 60).toFixed(2); }), backgroundColor: C.travel, borderRadius: { topRight: 4, bottomRight: 4 }, barPercentage: 0.8 }] },
      options: { indexAxis: "y", maintainAspectRatio: false,
                 animation: REDUCED ? false : { duration: 900, delay: function (c) { return c.type === "data" ? c.dataIndex * 18 + c.datasetIndex * 250 : 0; } },
                 plugins: { legend: { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 12, color: C.ink,
                              generateLabels: function () { return [{ text: t("leg_site"), fillStyle: C.ink3, strokeStyle: C.ink3, lineWidth: 0 }, { text: t("leg_travel"), fillStyle: C.travel, strokeStyle: C.travel, lineWidth: 0 }]; } } },
                            tooltip: Object.assign({}, tipCfg, { displayColors: false, callbacks: { label: function (c) { return c.dataset.label + t("colon") + NF1.format(c.parsed.x) + " h"; } } }) },
                 scales: { x: { stacked: true, beginAtZero: true, grid: grid, title: { display: true, text: t("hours"), color: C.ink2 } },
                           y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false, font: { family: "'IBM Plex Sans Condensed', sans-serif", size: 11 } } } } }
    });
    table();
  }
  function table() {
    var c = TX.col;
    var cols = [[c.res, function (r) { return r.id; }], [c.jobs, function (r) { return r.jobs; }], [c.late, function (r) { return r.late; }],
                [c.site, function (r) { return r.work / 60; }], [c.travel, function (r) { return r.travel / 60; }], [c.km, function (r) { return r.km; }]];
    if (D.color_by === "group") cols.splice(1, 0, [c.group, function (r) { var g = D.groups.filter(function (x) { return x.id === r.group; })[0]; return g ? g.label : ""; }]);
    var sort = { i: 2 + (D.color_by === "group" ? 1 : 0) - 1, dir: -1 };
    var wrap = $("res-table");
    function draw() {
      var rows = D.resources.slice().sort(function (a, b) { var x = cols[sort.i][1](a), y = cols[sort.i][1](b); return (x > y ? 1 : x < y ? -1 : 0) * sort.dir; });
      var tb0 = el("table"), th = el("tr");
      cols.forEach(function (col, i) {
        var h = el("th", { scope: "col", tabindex: "0" }, col[0]);
        if (i === sort.i) h.setAttribute("aria-sort", sort.dir < 0 ? "descending" : "ascending");
        var go = function () { sort = { i: i, dir: sort.i === i ? -sort.dir : -1 }; draw(); };
        h.addEventListener("click", go); h.addEventListener("keydown", function (e) { if (e.key === "Enter") go(); });
        th.appendChild(h);
      });
      var thead = el("thead"); thead.appendChild(th); tb0.appendChild(thead);
      var tb = el("tbody");
      rows.forEach(function (r) {
        var tr0 = el("tr");
        cols.forEach(function (col) { var v = col[1](r); tr0.appendChild(el("td", null, typeof v === "number" ? NF1.format(Math.round(v * 10) / 10) : v)); });
        tb.appendChild(tr0);
      });
      tb0.appendChild(tb); wrap.innerHTML = ""; wrap.appendChild(tb0);
    }
    draw();
  }

  /* ---------- aide : tout ce qu'il faut pour lire le plan sans personne à côté ---------- */
  function help() {
    var m = D.meta, k = D.kpis, u = units();
    var un = k.submitted - k.allocated;
    $("help-body").innerHTML = TX.help({
      sim: m.source === "sandbox", payloadUrl: m.payload_url ? esc(m.payload_url) : "", computedAt: m.computed_at ? esc(dateText(m.computed_at)) : "",
      R: esc(u.resources || word("resource", 2)), J: esc(u.jobs || word("job", 2)),
      nRes: NF.format(m.volumetry.resources), nJobs: NF.format(m.volumetry.jobs), goal: esc(goalText()),
      colorBy: D.color_by, roadsBy: (D.meta || {}).roads, roads: D.resources.some(function (r) { return r.roads && Object.keys(r.roads).length; }), groupList: D.groups.map(function (g) { return '<span class="sw" style="background:' + g.color + '"></span>' + esc(g.label); }).join(", "),
      multiDay: D.days.length > 1, credits: k.credits != null ? NF.format(k.credits) : null,
      un: un, unTxt: NF.format(un), submitted: NF.format(k.submitted)
    });
    var dlg = $("help");
    $("help-open").addEventListener("click", function () { pause(); if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", ""); });
    $("help-close").addEventListener("click", function () { dlg.close ? dlg.close() : dlg.removeAttribute("open"); });
    dlg.addEventListener("click", function (e) { if (e.target === dlg) dlg.close(); });
  }

  /* ---------- onglets ---------- */
  function tabs() {
    var map_ = { map: "view-map", gantt: "view-gantt", stats: "view-stats" };
    var order = ["map", "gantt", "stats"];
    function show(name) {
      S.tab = name;
      order.forEach(function (n) {
        $("tab-" + n).setAttribute("aria-selected", n === name ? "true" : "false");
        $("tab-" + n).tabIndex = n === name ? 0 : -1;
        $(map_[n]).hidden = n !== name;
      });
      if (name === "map" && map) map.invalidateSize();
      if (name === "gantt" && !ganttBuilt) buildGantt();
      if (name === "stats" && !statsBuilt) buildStats();
    }
    order.forEach(function (n, i) {
      var b = $("tab-" + n);
      b.addEventListener("click", function () { show(n); });
      b.addEventListener("keydown", function (e) {
        var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (d) { var nx = order[(i + d + 3) % 3]; show(nx); $("tab-" + nx).focus(); }
      });
    });
    var h = (location.hash || "").slice(1);
    if (map_[h]) show(h);
  }

  function start(data) {
    D = data;
    tip = $("tip");
    var title = metaText("title") || t("title");
    document.title = title || document.title;
    $("title").textContent = title || $("title").textContent;
    buildSegments();
    header(); kpis(); groupsUI(); resList();
    if (window.L) buildMap(); else $("map").textContent = t("no_map");
    ribbon(); tabs(); help(); langSwitch();
    setTime(segs[0].a);
    $("app").removeAttribute("aria-busy");
    if (!REDUCED && S.tab === "map") setTimeout(function () { if (!S.playing && timeToPos(S.t) < 0.01) play(); }, 1500);
  }
  function boot() {
    if (window.NOMADIA_PLAN) return start(window.NOMADIA_PLAN);
    if (window.NOMADIA_PLAN_URL) {
      fetch(window.NOMADIA_PLAN_URL).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(start)
        .catch(function (e) { $("title").textContent = t("load_err", e.message); });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
