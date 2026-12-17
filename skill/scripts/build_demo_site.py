#!/usr/bin/env python3
"""
Construit le site de démo (GitHub Pages) : des exemples planifiés par l'API RÉELLE (environnement de test),
une page d'accueil animée et, pour chaque exemple, le visualiseur (carte rejouable, planning, analyse).
Lancé par .github/workflows/pages.yml.

Coût : les 4 petits exemples par métier sont recalculés à chaque construction (~600 crédits). Les 9 exemples
à grand ou moyen volume (~110 000 crédits ensemble) ne sont recalculés que si leur fichier a changé ou si on le demande
(--refresh-volume) : sinon on reprend le plan déjà publié sur le site, s'il a été calculé pour le même fichier.

Usage :
    NOMADIA_TEST_API_KEY=… python3 build_demo_site.py -o site/              # appels réels
    NOMADIA_TEST_API_KEY=… python3 build_demo_site.py -o site/ --refresh-volume
    python3 build_demo_site.py -o site/ --sandbox                            # aperçu local, plans du SIMULATEUR (marqués)
"""
import argparse
import html
import json
import os
import shutil
import sys
import urllib.request
from datetime import datetime, timezone

for _s in (sys.stdin, sys.stdout, sys.stderr):  # Windows : console en UTF-8 (accents)
    getattr(_s, "reconfigure", lambda **k: None)(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import live_check  # noqa: E402
import plan_map  # noqa: E402
import road_routes  # noqa: E402

EXAMPLES = os.path.join(os.path.dirname(HERE), "examples")
VIEWER = os.path.join(os.path.dirname(HERE), "viewer")
SITE_URL = os.environ.get("NOMADIA_DEMO_URL", "https://bicher20.github.io/FSM-API-Copilote/")

# (fichier, titre, lieu, description, unités) — les unités nomment les ressources et les jobs dans le métier.
VOLUME = [
    ("livraison_paris_800", "Livraison urbaine : 800 colis en une journée", "Paris, 20 arrondissements",
     "40 camionnettes au départ de Gennevilliers et de Rungis, 40 colis par arrondissement, des créneaux de deux "
     "heures et une circulation dense (temps de trajet majorés de 35 %).",
     {"resources": "camionnettes", "jobs": "livraisons", "groups": "Hubs", "short": "800 livraisons à Paris"}),
    ("maintenance_grand_ouest", "Maintenance multi-agences sur deux jours", "Nantes, Rennes, Angers et Le Mans",
     "48 techniciens répartis dans 4 agences, 7 types de prestation qui demandent chacun leurs compétences, "
     "des urgences à traiter le matin et la pause déjeuner.",
     {"resources": "techniciens", "jobs": "interventions", "groups": "Agences"}),
    ("soins_domicile_lyon", "Soins infirmiers à domicile", "Lyon",
     "30 infirmières qui partent de chez elles, une tournée le matin et une le soir, et des injections d'insuline "
     "à heure fixe où aucun retard n'est permis.",
     {"resources": "infirmières", "jobs": "visites"}),
    ("fibre_hauts_de_france", "Raccordements fibre", "Lille, Arras et Amiens",
     "36 techniciens, dont certains équipés d'une nacelle, des interventions de 1 h 30 à 3 h sur deux jours et "
     "une charge répartie équitablement entre eux.",
     {"resources": "techniciens", "jobs": "raccordements", "groups": "Dépôts"}),
]
METIERS = [
    # Maintenance et installation
    ("sav_electromenager_toulouse", "Service après-vente électroménager", "Toulouse",
     "18 techniciens qui partent de chez eux, 120 pannes, un créneau matin ou après-midi promis au client, "
     "les frigos en priorité.", {"resources": "techniciens", "jobs": "dépannages"}),
    ("ascenseurs_idf", "Maintenance d'ascenseurs", "Saint-Denis et Ivry",
     "24 techniciens, 200 visites préventives sur deux jours et 12 personnes bloquées à secourir en moins de 45 min.",
     {"resources": "techniciens", "jobs": "visites", "groups": "Agences"}),
    ("solaire_occitanie", "Pose de panneaux solaires", "Montpellier et Nîmes",
     "10 équipes, chantiers de 3 à 5 h, mise en service par un électricien habilité, charge équilibrée.",
     {"resources": "équipes", "jobs": "chantiers", "groups": "Dépôts"}),
    ("bornes_irve_grand_est", "Bornes de recharge électrique", "Strasbourg, Metz et Nancy",
     "12 techniciens habilités IRVE sur deux jours : installations, entretiens, et pannes de bornes rapides à traiter "
     "le matin par les seuls techniciens P2.", {"resources": "techniciens", "jobs": "interventions", "groups": "Agences"}),
    ("pare_brise_val_de_loire", "Pare-brise à domicile", "Tours, Blois et Orléans",
     "9 techniciens, 55 rendez-vous sur créneau de deux heures ; les remplacements avec caméra à recalibrer vont aux "
     "techniciens équipés.", {"resources": "techniciens", "jobs": "rendez-vous", "groups": "Centres"}),
    ("ramonage_alpes", "Ramonage en montagne", "Grenoble, Annecy et Chambéry",
     "12 ramoneurs sur deux jours, 120 conduits : cheminées, poêles à granulés pour les ramoneurs formés, conduits gaz.",
     {"resources": "ramoneurs", "jobs": "ramonages", "groups": "Agences"}),
    # Hygiène et environnement
    ("proprete_bureaux_lille", "Propreté de bureaux en soirée", "Lille",
     "28 agents de 17 h 30 à 23 h, 110 bureaux à nettoyer après le départ des salariés, vitrerie par des agents formés.",
     {"resources": "agents", "jobs": "bureaux"}),
    ("deratisation_bordeaux", "Dératisation et désinsectisation", "Bordeaux",
     "12 techniciens certifiés, 100 traitements : restaurants avant le service de midi, particuliers sur créneau, "
     "pigeons confiés aux spécialistes.", {"resources": "techniciens", "jobs": "traitements"}),
    ("collecte_bennes_nantes", "Collecte de bennes de chantier", "Nantes et Saint-Nazaire",
     "10 camions dont 2 avec grue, 70 poses, échanges et enlèvements de bennes sur les chantiers.",
     {"resources": "camions", "jobs": "rotations", "groups": "Dépôts"}),
    # Livraison et distribution
    ("distribution_boissons_lyon", "Distribution de boissons aux restaurants", "Lyon",
     "14 chauffeurs, 150 cafés, hôtels et restaurants : la plupart à livrer avant le coup de feu de midi.",
     {"resources": "chauffeurs", "jobs": "livraisons"}),
    ("portage_repas_rouen", "Portage de repas à domicile", "Rouen",
     "18 livreurs, 150 repas pour des personnes âgées, tous avant midi et un quart à heure fixe, sans retard permis.",
     {"resources": "livreurs", "jobs": "repas"}),
    # Visites commerciales
    ("merchandising_paca", "Merchandising en magasin", "Marseille, Toulon et Nice",
     "15 merchandisers, 170 magasins sur deux jours, hypermarchés en priorité, le moins de personnes possible.",
     {"resources": "merchandisers", "jobs": "magasins", "groups": "Secteurs"}),
    ("delegues_pharma_bretagne", "Visites médicales sur une semaine", "Rennes, Brest, Quimper et Vannes",
     "8 délégués qui partent de chez eux, 240 visites du lundi au vendredi : médecins, pharmacies, et rendez-vous "
     "fixés à l'hôpital.", {"resources": "délégués", "jobs": "visites"}),
    # Soins aux animaux
    ("veterinaire_equin_normandie", "Vétérinaires équins", "Caen et Deauville",
     "6 vétérinaires, 40 visites de haras : échographies par la spécialiste, coliques à voir dans l'heure.",
     {"resources": "vétérinaires", "jobs": "visites", "groups": "Cliniques"}),
    ("toilettage_canin_cote_azur", "Toilettage canin à domicile", "Nice, Antibes et Cannes",
     "8 toiletteurs en camion aménagé qui partent de chez eux, 40 rendez-vous de 1 h à 1 h 30 sur créneau.",
     {"resources": "toiletteurs", "jobs": "rendez-vous"}),
]
FAMILIES = {
    "Maintenance et installation": ["sav_electromenager_toulouse", "ascenseurs_idf", "solaire_occitanie", "bornes_irve_grand_est",
                                    "pare_brise_val_de_loire", "ramonage_alpes"],
    "Hygiène et environnement": ["proprete_bureaux_lille", "deratisation_bordeaux", "collecte_bennes_nantes"],
    "Livraison et distribution": ["distribution_boissons_lyon", "portage_repas_rouen"],
    "Visites commerciales": ["merchandising_paca", "delegues_pharma_bretagne"],
    "Soins aux animaux": ["veterinaire_equin_normandie", "toilettage_canin_cote_azur"],
}
SECTORS = [
    ("maintenance_cvc_lyon", "Maintenance chauffage et climatisation", "Lyon",
     "6 techniciens, compétences gaz, froid et électricité, une urgence.", {"resources": "techniciens"}),
    ("soins_domicile_marseille", "Soins infirmiers à domicile", "Marseille",
     "5 infirmières, insuline avant 7 h 45 sans retard possible.", {"resources": "infirmières", "jobs": "visites"}),
    ("livraison_idf", "Livraison d'électroménager", "Île-de-France",
     "6 camions, créneaux de deux heures, le moins de camions possible.", {"resources": "camions", "jobs": "livraisons"}),
    ("btp_bordeaux_2jours", "Chantiers sur deux jours", "Bordeaux",
     "4 compagnons, chantiers découpables, charge équilibrée.", {"resources": "compagnons", "jobs": "chantiers"}),
]
NF = lambda n: f"{n:,.0f}".replace(",", " ")  # noqa: E731  (espace fine insécable, à la française)


# Version anglaise de chaque exemple (titre, lieu, description, unités) : les tuples ci-dessus restent la référence
# française. Anglais britannique, comme les dates et nombres en-GB du visualiseur.
EN = {
    "livraison_paris_800": ("Urban delivery: 800 parcels in one day", "Paris, all 20 arrondissements",
                            "40 vans leaving from Gennevilliers and Rungis, 40 parcels per arrondissement, two-hour delivery "
                            "slots and heavy traffic (travel times increased by 35%).",
                            {"resources": "vans", "jobs": "deliveries", "groups": "Hubs", "short": "800 deliveries in Paris"}),
    "maintenance_grand_ouest": ("Multi-branch maintenance over two days", "Nantes, Rennes, Angers and Le Mans",
                                "48 technicians across 4 branches, 7 service types that each call for their own skills, "
                                "emergencies to handle in the morning, and a lunch break.",
                                {"resources": "technicians", "jobs": "jobs", "groups": "Branches"}),
    "soins_domicile_lyon": ("Home nursing care", "Lyon",
                            "30 nurses who start from home, a morning round and an evening round, and insulin injections at "
                            "fixed times where no delay is allowed.", {"resources": "nurses", "jobs": "visits"}),
    "fibre_hauts_de_france": ("Fibre broadband installations", "Lille, Arras and Amiens",
                              "36 technicians, some with an aerial lift, jobs of 1.5 to 3 hours over two days, and the "
                              "workload shared evenly between them.",
                              {"resources": "technicians", "jobs": "installations", "groups": "Depots"}),
    "sav_electromenager_toulouse": ("Home appliance repairs", "Toulouse",
                                    "18 technicians who start from home, 120 breakdowns, a morning or afternoon slot promised "
                                    "to each customer, fridges first.", {"resources": "technicians", "jobs": "repairs"}),
    "ascenseurs_idf": ("Lift maintenance", "Saint-Denis and Ivry",
                       "24 technicians, 200 preventive visits over two days, and 12 people stuck in lifts to rescue within "
                       "45 minutes.", {"resources": "technicians", "jobs": "visits", "groups": "Branches"}),
    "solaire_occitanie": ("Solar panel installation", "Montpellier and Nîmes",
                          "10 crews, 3- to 5-hour jobs, commissioning by a certified electrician, and a balanced workload.",
                          {"resources": "crews", "jobs": "installations", "groups": "Depots"}),
    "bornes_irve_grand_est": ("EV charging points", "Strasbourg, Metz and Nancy",
                              "12 EV-certified technicians over two days: installations, servicing, and rapid-charger "
                              "breakdowns to fix in the morning, by level-2 technicians only.",
                              {"resources": "technicians", "jobs": "jobs", "groups": "Branches"}),
    "pare_brise_val_de_loire": ("Mobile windscreen repair", "Tours, Blois and Orléans",
                                "9 technicians, 55 appointments in two-hour slots; replacements with a camera to recalibrate "
                                "go to technicians with the right equipment.",
                                {"resources": "technicians", "jobs": "appointments", "groups": "Centres"}),
    "ramonage_alpes": ("Chimney sweeping in the Alps", "Grenoble, Annecy and Chambéry",
                       "12 sweeps over two days, 120 flues: open fireplaces, pellet stoves for trained sweeps, and gas flues.",
                       {"resources": "sweeps", "jobs": "flues", "groups": "Branches"}),
    "proprete_bureaux_lille": ("Evening office cleaning", "Lille",
                               "28 cleaners from 17:30 to 23:00, 110 offices to clean once staff have left, window cleaning "
                               "by trained cleaners.", {"resources": "cleaners", "jobs": "offices"}),
    "deratisation_bordeaux": ("Pest control", "Bordeaux",
                              "12 certified technicians, 100 treatments: restaurants before the lunch service, households in "
                              "booked slots, pigeons left to the specialists.", {"resources": "technicians", "jobs": "treatments"}),
    "collecte_bennes_nantes": ("Skip hire for building sites", "Nantes and Saint-Nazaire",
                               "10 trucks, 2 of them with a crane, 70 skip drop-offs, swaps and collections on building sites.",
                               {"resources": "trucks", "jobs": "skip runs", "groups": "Depots"}),
    "distribution_boissons_lyon": ("Drinks delivery to restaurants", "Lyon",
                                   "14 drivers, 150 cafés, hotels and restaurants, most of them to be delivered before the "
                                   "lunchtime rush.", {"resources": "drivers", "jobs": "deliveries"}),
    "portage_repas_rouen": ("Meals on wheels", "Rouen",
                            "18 drivers, 150 meals for elderly people, all before noon and a quarter of them at a fixed time, "
                            "with no delay allowed.", {"resources": "drivers", "jobs": "meals"}),
    "merchandising_paca": ("In-store merchandising", "Marseille, Toulon and Nice",
                           "15 merchandisers, 170 stores over two days, hypermarkets first, with as few people as possible.",
                           {"resources": "merchandisers", "jobs": "stores", "groups": "Areas"}),
    "delegues_pharma_bretagne": ("Medical sales visits over a week", "Rennes, Brest, Quimper and Vannes",
                                 "8 reps who start from home, 240 visits from Monday to Friday: doctors, pharmacies, and "
                                 "fixed appointments at the hospital.", {"resources": "reps", "jobs": "visits"}),
    "veterinaire_equin_normandie": ("Equine vets", "Caen and Deauville",
                                    "6 vets, 40 stud farm visits: ultrasound scans by the specialist, colic cases to be seen "
                                    "within the hour.", {"resources": "vets", "jobs": "visits", "groups": "Clinics"}),
    "toilettage_canin_cote_azur": ("Mobile dog grooming", "Nice, Antibes and Cannes",
                                   "8 groomers in fitted-out vans who start from home, 40 appointments of 1 to 1.5 hours in "
                                   "booked slots.", {"resources": "groomers", "jobs": "appointments"}),
    "maintenance_cvc_lyon": ("Heating and air-conditioning maintenance", "Lyon",
                             "6 technicians, gas, refrigeration and electrical skills, one emergency.",
                             {"resources": "technicians"}),
    "soins_domicile_marseille": ("Home nursing care", "Marseille",
                                 "5 nurses, insulin before 07:45 with no delay allowed.", {"resources": "nurses", "jobs": "visits"}),
    "livraison_idf": ("Home appliance delivery", "Greater Paris",
                      "6 trucks, two-hour slots, as few trucks as possible.", {"resources": "trucks", "jobs": "deliveries"}),
    "btp_bordeaux_2jours": ("Building work over two days", "Bordeaux",
                            "4 tradespeople, jobs that can be split, a balanced workload.",
                            {"resources": "tradespeople", "jobs": "jobs"}),
}
FAMILIES_EN = {"Maintenance et installation": "Maintenance & installation", "Hygiène et environnement": "Hygiene & environment",
               "Livraison et distribution": "Delivery & distribution", "Visites commerciales": "Sales visits",
               "Soins aux animaux": "Animal care"}
LANGS = ("fr", "en")
PORTAL = "https://scheduler-api-test.nomadia-app.com/dashboard/cles-api"
REPO = "https://github.com/bicher20/FSM-API-Copilote"
# L'adresse mail de contact n'est jamais écrite dans le dépôt : elle vient de la variable NOMADIA_CONTACT_EMAIL
# (variable du dépôt GitHub, définie par son propriétaire). Sans elle, seul le téléphone est affiché.
CONTACT_EMAIL = os.environ.get("NOMADIA_CONTACT_EMAIL", "").strip()
PHONE = "+33 7 80 90 16 25"
MAIL = f'<a href="mailto:{html.escape(CONTACT_EMAIL)}">{html.escape(CONTACT_EMAIL)}</a>' if CONTACT_EMAIL else ""
REACH = ", ".join(x for x in (MAIL, PHONE) if x)  # « adresse, téléphone » ou le téléphone seul

# Textes de la page d'accueil, par langue. {short}, {n}, {date}, {used}, {what}, {place}, {title} sont remplis à la construction.
GALLERY = {
    "fr": {
        "title": "Tournées planifiées par l'API Scheduler de Nomadia : exemples",
        "meta": "Des plans de tournées réels, de 6 à 800 interventions, calculés par l'API Scheduler de Nomadia. Carte animée, "
                "planning et analyse pour chaque exemple.",
        "h1": "Des tournées de terrain planifiées en quelques secondes",
        "lede": "Livraison, maintenance, soins, dératisation, ramonage, bornes de recharge… : une vingtaine de métiers et de vrais "
                "volumes, envoyés tels quels à l'API Scheduler de Nomadia. Chaque plan se rejoue sur la carte, heure par heure.",
        "cta": "Rejouer la journée de {short}",
        "free": 'Gratuit, sans clé ni compte. <a href="#questions">Comment lire ces plans</a>',
        "open_plan": "Ouvrir ce plan",
        "big_h": "Grands volumes",
        "big_sub": "Des centaines d'interventions, plusieurs dépôts, des compétences, des créneaux clients et des pauses. Les données "
                   "sont fictives mais construites comme celles d'un vrai client.",
        "more_h": "{n} autres métiers, des plus courants aux plus pointus",
        "more_sub": "Chaque métier a sa règle forte : un créneau promis au client, une urgence à traiter dans l'heure, une "
                    "habilitation, des horaires d'ouverture, le travail en soirée, une semaine entière.",
        "chips_aria": "Filtrer par famille de métiers", "all": "Tous",
        "small_h": "Petits exemples pour comprendre",
        "small_sub": "Petits plans pour lire chaque règle une par une : compétences, urgence, insuline à heure fixe, chantier "
                     "découpé sur deux jours.",
        "faq_h": "Questions fréquentes",
        "faq_sub": "Tout ce qu'il faut savoir pour lire ces plans seul, sans personne à côté.",
        "faq": [
            ("Faut-il une clé API pour regarder ces plans ?",
             "<p>Non. Consulter ce site est gratuit et ne demande ni clé, ni compte, ni installation.</p>\n"
             "        <p>Une clé n'est utile que pour calculer <em>vos</em> plans avec <em>vos</em> données (voir plus bas). Si une "
             "carte affiche « API KEY REQUIRED », ce n'est pas Nomadia : votre navigateur montre une ancienne version de la page, "
             "rechargez-la avec Ctrl + Maj + R (Cmd + Maj + R sur Mac).</p>"),
            ("Ces plans sont-ils vraiment calculés par l'API ?",
             "<p>Oui, quand le point vert en haut de page l'indique. Chaque exemple est un fichier JSON du dépôt, envoyé tel quel à "
             "<code>POST /v1/schedule</code> sur l'environnement de test de Nomadia. La page affiche la réponse sans retouche ; "
             "chaque plan donne la date du calcul et un lien vers la requête envoyée.</p>\n"
             "        <p>Un point orange et la mention « SIMULATEUR » signalent au contraire un aperçu local, qui ne cherche pas la "
             "meilleure solution.</p>"),
            ("Le trafic est-il pris en compte ?",
             "<p>Il faut distinguer le calcul du dessin. <b>Le plan</b> (qui fait quoi, dans quel ordre, à quelle heure) est "
             "calculé par l'API Nomadia avec ses propres temps de trajet, qui dépendent de l'heure de la journée : les heures et "
             "les kilomètres affichés sont les siens, sans retouche.</p>\n"
             "        <p><b>Le dessin des routes</b> vient d'un autre service : NextBillion, avec le trafic habituel à l'heure de départ "
             "de chaque tournée, ou à défaut OSRM (OpenStreetMap), sans trafic. Chaque page dit lequel dans « Comment lire ce "
             "plan ». Le dessin ne change ni les heures ni les kilomètres du plan.</p>"),
            ("Les données sont-elles réelles ?",
             "<p>Elles sont fictives mais construites comme celles d'un client : de vraies villes et agences, des adresses réparties "
             "autour, des durées, des créneaux promis, des compétences, des pauses et des urgences. Aucune donnée personnelle.</p>"),
            ("Comment lire une page de plan ?",
             "<p>Chaque page a un bouton « Comment lire ce plan » qui explique tout. En bref : la carte montre les tournées (une "
             "couleur par agence), la frise du bas rejoue la journée, l'onglet Planning montre l'emploi du temps de chaque "
             "ressource, l'onglet Analyse les chiffres.</p>"),
            ("Pourquoi certaines interventions ne sont pas planifiées ?",
             "<p>L'API donne la raison de chacune : pas assez de temps dans la journée, ressources compétentes déjà pleines, "
             "compétence absente, horaires incompatibles. Ce n'est pas une panne, c'est l'information qui dit s'il faut plus de "
             "monde, des créneaux plus larges ou une autre répartition. Exemple à Paris : en ville dense, une camionnette fait "
             "environ 22 arrêts par jour, donc 40 camionnettes ne livrent pas 800 colis.</p>"),
            ("Pourquoi les tournées sont-elles en ligne droite ?",
             "<p>Les traits relient les arrêts dans l'ordre, pour la lisibilité. Ce n'est pas l'itinéraire routier : les heures, "
             "les temps de trajet et les distances affichés, eux, viennent de l'API.</p>"),
            ("Que sont les crédits affichés ?",
             "<p>Le coût d'un calcul sur le compte : 5 + nombre de ressources × interventions planifiées. Une requête refusée ne "
             "coûte rien, et regarder ce site non plus. Les plans d'ici ont été calculés une fois sur le compte de test de "
             "Nomadia.</p>"),
            ("Comment essayer avec mes propres données ?",
             "<ol>\n"
             f'          <li>Créez un compte et une clé sur le <a href="{PORTAL}">portail des clés de l\'environnement de test</a>. '
             "La clé n'est affichée qu'une fois : gardez-la secrète, ne l'envoyez ni par mail ni par chat.</li>\n"
             f'          <li>Installez le <a href="{REPO}">copilote d\'intégration</a> (une ligne, voir son README). Sans clé, il '
             "fonctionne déjà avec un simulateur local.</li>\n"
             "          <li>Remplissez les deux fichiers CSV (interventions et techniciens) : il les convertit en requête, vérifie "
             "tout gratuitement, montre le coût, puis trace le plan comme ici.</li>\n"
             "        </ol>"),
            ("Environnement de test ou de production ?",
             "<p>Tout passe par l'environnement de test (<code>scheduler-api-test.nomadia-app.com</code>) : même moteur, sans "
             "risque pour une exploitation réelle. Le passage en production se fait avec Nomadia, le moment venu.</p>"),
            ("Qui contacter ?", f"<p>Marouane Bicher, Nomadia : {REACH}.</p>"),
        ],
        "footer": f'Mis à jour le {{date}} (UTC). Exemples : <a href="{REPO}/tree/main/skill/examples">skill/examples</a>.',
        "contact": f"Contact : Marouane Bicher, {REACH}",
        "src_sim": "SIMULATEUR local : aperçu de mise en page, pas un vrai calcul d'optimisation",
        "src_api": "Plans calculés par l'API Nomadia (environnement de test)",
        "replay": "Rejouer la journée", "missing": "plan indisponible lors de cette mise à jour",
        "tot_jobs": "interventions planifiées dans ces exemples", "tot_res": "ressources", "tot_max": "jobs dans le plus gros plan",
        "caption": "Les {used} tournées de {what}, {place}, telles que l'API les a calculées.",
        "alt": "{used} tournées tracées sur un fond clair, une couleur par dépôt",
        "page_title": "{title}, plan Nomadia",
    },
    "en": {
        "title": "Routes planned by the Nomadia Scheduler API: examples",
        "meta": "Real route plans, from 6 to 800 jobs, computed by the Nomadia Scheduler API. Animated map, schedule and "
                "analysis for every example.",
        "h1": "Field service routes, planned in seconds",
        "lede": "Deliveries, maintenance, home care, pest control, chimney sweeping, EV charging points… Some twenty trades at "
                "real-world volumes, sent as they are to the Nomadia Scheduler API. Replay any plan on the map, hour by hour.",
        "cta": "Replay a day of {short}",
        "free": 'Free, no key or account needed. <a href="#questions">How to read these plans</a>',
        "open_plan": "Open this plan",
        "big_h": "High volumes",
        "big_sub": "Hundreds of jobs, several depots, skills, customer time slots and breaks. The data is fictitious but built "
                   "the way a real customer's would be.",
        "more_h": "{n} more trades, from the everyday to the highly specialised",
        "more_sub": "Each trade comes with its own hard rule: a time slot promised to the customer, an emergency to handle within "
                    "the hour, a certification, opening hours, evening work, a whole week.",
        "chips_aria": "Filter by trade family", "all": "All",
        "small_h": "Small examples to learn the rules",
        "small_sub": "Small plans that show one rule at a time: skills, emergencies, insulin at a fixed time, a job split over "
                     "two days.",
        "faq_h": "Frequently asked questions",
        "faq_sub": "Everything you need to read these plans on your own.",
        "faq": [
            ("Do I need an API key to view these plans?",
             "<p>No. This site is free to browse and needs no key, account or installation.</p>\n"
             "        <p>A key is only needed to compute <em>your</em> plans with <em>your</em> data (see below). If a map shows "
             "“API KEY REQUIRED”, that is not Nomadia: your browser is showing an old version of the page. Reload it with "
             "Ctrl + Shift + R (Cmd + Shift + R on a Mac).</p>"),
            ("Are these plans really computed by the API?",
             "<p>Yes, whenever the green dot at the top of the page says so. Each example is a JSON file from the repository, "
             "sent as it is to <code>POST /v1/schedule</code> on Nomadia's test environment. The page shows the response "
             "untouched; every plan gives the date it was computed and a link to the request that was sent.</p>\n"
             "        <p>An orange dot and the word “SIMULATOR” mean the opposite: a local preview that does not look for the "
             "best solution.</p>"),
            ("Is traffic taken into account?",
             "<p>Keep the calculation and the drawing apart. <b>The plan</b> (who does what, in which order, at what time) is "
             "computed by the Nomadia API with its own travel times, which depend on the time of day: the times and distances "
             "shown are its own, untouched.</p>\n"
             "        <p><b>The road lines</b> come from another service: NextBillion, with typical traffic at each route's departure "
             "time, or otherwise OSRM (OpenStreetMap), without traffic. Each page says which in “How to read this plan”. The "
             "drawing changes neither the times nor the distances of the plan.</p>"),
            ("Is the data real?",
             "<p>It is fictitious but built like a customer's: real cities and branches, addresses spread around them, job "
             "durations, promised time slots, skills, breaks and emergencies. No personal data.</p>"),
            ("How do I read a plan page?",
             "<p>Every page has a “How to read this plan” button that explains everything. In short: the map shows the routes "
             "(one colour per branch), the timeline at the bottom replays the day, the Schedule tab shows each resource's "
             "timetable and the Analysis tab shows the figures.</p>"),
            ("Why are some jobs left unscheduled?",
             "<p>The API gives the reason for each one: not enough time in the day, qualified resources already fully booked, a "
             "missing skill, incompatible hours. It is not a failure: it tells you whether you need more people, wider time "
             "slots or a different split. An example from Paris: in dense city traffic a van makes about 22 stops a day, so 40 "
             "vans cannot deliver 800 parcels.</p>"),
            ("Why are the routes drawn as straight lines?",
             "<p>The lines join the stops in order, to keep the map readable. They are not the road route: the times, travel "
             "durations and distances shown do come from the API.</p>"),
            ("What are the credits shown?",
             "<p>The cost of one computation on the account: 5 + number of resources × scheduled jobs. A rejected request costs "
             "nothing, and neither does browsing this site. The plans here were computed once on Nomadia's test account.</p>"),
            ("How can I try it with my own data?",
             "<ol>\n"
             f'          <li>Create an account and a key on the <a href="{PORTAL}">test environment key portal</a>. The key is '
             "shown only once: keep it secret and never send it by email or chat.</li>\n"
             f'          <li>Install the <a href="{REPO}">integration copilot</a> (one line, see its README). Even without a key, '
             "it works straight away with a local simulator.</li>\n"
             "          <li>Fill in the two CSV files (jobs and technicians): the copilot turns them into a request, checks "
             "everything for free, shows the cost, then draws the plan just like here.</li>\n"
             "        </ol>"),
            ("Test or production environment?",
             "<p>Everything runs on the test environment (<code>scheduler-api-test.nomadia-app.com</code>): same engine, no "
             "risk to live operations. Moving to production is arranged with Nomadia when the time comes.</p>"),
            ("Who should I contact?", f"<p>Marouane Bicher, Nomadia: {REACH}.</p>"),
        ],
        "footer": f'Updated {{date}} (UTC). Examples: <a href="{REPO}/tree/main/skill/examples">skill/examples</a>.',
        "contact": f"Contact: Marouane Bicher, {REACH}",
        "src_sim": "LOCAL SIMULATOR: layout preview, not a real optimisation run",
        "src_api": "Plans computed by the Nomadia API (test environment)",
        "replay": "Replay the day", "missing": "plan unavailable in this update",
        "tot_jobs": "jobs scheduled across these examples", "tot_res": "resources", "tot_max": "jobs in the largest plan",
        "caption": "The {used} routes for {what} ({place}), as computed by the API.",
        "alt": "{used} routes drawn on a light background, one colour per depot",
        "page_title": "{title} – Nomadia plan",
    },
}


def nf(n, lang="fr"):
    """Nombre entier formaté : espace fine à la française, virgule des milliers en anglais."""
    return NF(n) if lang == "fr" else f"{n:,.0f}"


def texts(name, fr, lang):
    """(titre, lieu, description, unités) d'un exemple dans la langue voulue ; repli sur le français."""
    return EN.get(name, fr) if lang == "en" else fr


def call_api(payload, timeout):
    key = os.environ.get("NOMADIA_TEST_API_KEY")
    base = os.environ.get("NOMADIA_BASE_URL") or live_check.DEFAULT_URL
    import time
    for wait in (20, 60, 120, None):  # 502 engine_error et 504 sont souvent passagers : on réessaie avant d'abandonner
        st, body = live_check.post(base, "/v1/schedule", key, payload, timeout=timeout)
        if st not in (502, 504) or wait is None:
            break
        print(f"  HTTP {st} {body.get('code', '')} : nouvel essai dans {wait} s")
        time.sleep(wait)
    if st != 200:
        raise RuntimeError(f"HTTP {st} {body.get('code')} {str(body.get('details', ''))[:300]}")
    return body


def previous(name):
    """Plan déjà publié sur le site (modèle du visualiseur), ou None."""
    try:
        req = urllib.request.Request(f"{SITE_URL}data/{name}.json", headers={"User-Agent": "FSM-API-Copilote/site"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except Exception:
        return None


def warn(msg):
    print(("::warning::" if os.environ.get("GITHUB_ACTIONS") else "[ATTENTION] ") + msg)


def plan_for(name, folder, title, place, desc, units, kind, sandbox, refresh_volume, en=None):
    """en : (titre, lieu, description, unités) en anglais, rangés dans meta.i18n.en (le visualiseur s'en sert en anglais)."""
    with open(os.path.join(EXAMPLES, folder, name + ".json"), encoding="utf-8") as f:
        payload = json.load(f)
    meta = {"title": title, "place": place, "desc": desc, "units": units, "kind": kind,
            "payload_url": f"https://github.com/bicher20/FSM-API-Copilote/blob/main/skill/examples/{folder}/{name}.json"}
    meta["contact"] = {"email": CONTACT_EMAIL, "phone": PHONE}  # lu par l'aide du visualiseur
    if en:
        meta["i18n"] = {"en": dict(zip(("title", "place", "desc", "units"), en))}
    if sandbox:
        meta.update(source="sandbox", computed_at=datetime.now(timezone.utc).strftime("%d/%m/%Y"))
        return plan_map.viewmodel(payload, plan_map.demo_response(payload), meta), "simulateur"
    h = plan_map.payload_hash(payload)
    prev = previous(name)
    same = bool(prev and prev.get("meta", {}).get("source") == "api" and prev["meta"].get("payload_hash") == h)
    if kind == "volume" and same and not refresh_volume:
        prev["meta"].update({k: v for k, v in meta.items()})
        return prev, "repris du site (même fichier)"
    try:
        resp = call_api(payload, timeout=300 if kind == "volume" else 180)
    except RuntimeError as e:
        if same:
            warn(f"{name} : appel en échec ({e}), plan précédent conservé.")
            prev["meta"].update(meta)
            return prev, "précédent conservé"
        warn(f"{name} : appel en échec ({e}), exemple omis.")
        return None, str(e)
    meta.update(source="api", computed_at=datetime.now(timezone.utc).strftime("%d/%m/%Y"))
    return plan_map.viewmodel(payload, resp, meta), "calculé"


# ---------- dessins des tournées (SVG statique et données du canevas d'accueil) ----------

def _project(vm, w, h, pad):
    pts = [p for r in vm["resources"] for p in r["path"]] + [u["p"] for u in vm["unallocated"] if u["p"]]
    if not pts:
        return None
    import math
    lat0 = sum(p[0] for p in pts) / len(pts)
    k = math.cos(math.radians(lat0))
    xs, ys = [p[1] * k for p in pts], [-p[0] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    s = min((w - 2 * pad) / max(x1 - x0, 1e-6), (h - 2 * pad) / max(y1 - y0, 1e-6))
    ox, oy = (w - s * (x1 - x0)) / 2, (h - s * (y1 - y0)) / 2
    return lambda p: (round(ox + (p[1] * k - x0) * s, 1), round(oy + (-p[0] - y0) * s, 1))


def sketch(vm, w, h, pad=14, dots=True):
    pr = _project(vm, w, h, pad)
    out = [f'<svg class="sk" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">']
    if pr:
        for r in vm["resources"]:
            if len(r["path"]) > 1:
                line = [p for _rid, seg in road_routes.drawn_lines({"resources": [r]}) for p in seg] if r.get("roads") else r["path"]
                d = " ".join(f"{x},{y}" for x, y in map(pr, line[:: max(1, len(line) // 400)] + line[-1:]))
                out.append(f'<polyline points="{d}" fill="none" stroke="{r["color"]}" stroke-width="1.4" '
                           f'stroke-opacity=".8" stroke-linejoin="round"/>')
                if dots:
                    out.append("".join(f'<circle cx="{x}" cy="{y}" r="1.7" fill="{r["color"]}"/>'
                                       for x, y in map(pr, r["path"][1:-1])))
        for u in vm["unallocated"]:
            if u["p"]:
                x, y = pr(u["p"])
                out.append(f'<circle cx="{x}" cy="{y}" r="2" fill="#fff" stroke="#6b7787" stroke-width="1"/>')
        seen = set()
        for r in vm["resources"]:
            if r["depot"] and tuple(r["depot"]) not in seen and len({tuple(x["depot"] or ()) for x in vm["resources"]}) <= 12:
                seen.add(tuple(r["depot"]))
                x, y = pr(r["depot"])
                out.append(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="#14213d" stroke="{r["color"]}" stroke-width="2"/>')
    out.append("</svg>")
    return "".join(out)


def hero_data(vm):
    pr = _project(vm, 1400, 1000, 60)
    routes = []
    for r in vm["resources"]:
        if len(r["path"]) > 1:
            flat = []
            for x, y in map(pr, r["path"]):
                flat += [round(x / 1.4), round(y)]
            routes.append({"c": r["color"], "p": flat})
    depots, seen = [], set()
    for r in vm["resources"]:
        if r["depot"] and tuple(r["depot"]) not in seen and len(seen) < 12:
            seen.add(tuple(r["depot"]))
            x, y = pr(r["depot"])
            depots.append([round(x / 1.4), round(y), r["color"]])
    return {"routes": routes, "depots": depots}


def kpi_block(vm, lang="fr", units=None):
    k = vm["kpis"]
    u = units if units is not None else vm["meta"].get("units", {})
    pct = round(100 * k["allocated"] / k["submitted"]) if k["submitted"] else 0
    n = lambda x: nf(x, lang)  # noqa: E731
    late = k["late"] or 0
    if lang == "en":
        labels = (f'{u.get("jobs", "jobs")} scheduled ({pct}%)', u.get("resources", "resources"), "in total",
                  "late arrivals" if late != 1 else "late arrival", "credits")
    else:
        labels = (f'{u.get("jobs", "interventions")} planifiées ({pct} %)', u.get("resources", "ressources"), "au total",
                  "arrivées en retard" if late > 1 else "arrivée en retard", "crédits")
    items = [(f'{n(k["allocated"])}<small> / {n(k["submitted"])}</small>', labels[0]),
             (f'{n(k["used"])}<small> / {n(k["resources"])}</small>', labels[1]),
             (f'{n(k["km"])}<small> km</small>', labels[2]),
             (n(late), labels[3])]
    if k.get("credits") is not None:
        items.append((n(k["credits"]), labels[4]))
    return "".join(f"<div><dt>{html.escape(b)}</dt><dd>{a}</dd></div>" for a, b in items)


MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def stamp(dt, lang):
    """Date de mise à jour du pied de page (« 07/12/2026 à 14:03 », « 7 Dec 2026, 14:03 »)."""
    if lang == "en":
        return f"{dt.day} {MONTHS_EN[dt.month - 1]} {dt.year}, {dt:%H:%M}"
    return dt.strftime("%d/%m/%Y à %H:%M")


def lang_switch(lang, alt_href):
    """FR | EN en haut de la page d'accueil."""
    out = []
    for code in LANGS:
        if code == lang:
            out.append(f'<span aria-current="page" lang="{code}">{code.upper()}</span>')
        else:
            label = "English" if code == "en" else "Français"
            out.append(f'<a href="{alt_href}" hreflang="{code}" lang="{code}" title="{label}">{code.upper()}</a>')
    aria = "Language" if lang == "en" else "Langue"
    return f'<nav class="lang" aria-label="{aria}">' + '<span class="sep" aria-hidden="true">|</span>'.join(out) + "</nav>"


def build(out, sandbox=False, refresh_volume=False, roads=None):
    if roads is None:  # par défaut : routes en vrai, pas en aperçu local (le simulateur n'a pas d'accès réseau)
        roads = not sandbox
    os.makedirs(os.path.join(out, "data"), exist_ok=True)
    os.makedirs(os.path.join(out, "assets"), exist_ok=True)
    os.makedirs(os.path.join(out, "en"), exist_ok=True)
    for f in ("viewer.css", "viewer.js"):
        shutil.copy(os.path.join(VIEWER, f), os.path.join(out, "assets", f))
    done = {}
    for kind, folder, items in (("volume", "volumetrie", VOLUME), ("volume", "metiers", METIERS),
                                ("secteur", "secteurs", SECTORS)):
        for name, title, place, desc, units in items:
            vm, how = plan_for(name, folder, title, place, desc, units, kind, sandbox, refresh_volume, en=EN.get(name))
            if vm is None:
                continue
            if roads:  # tracés routiers (NextBillion avec trafic si clé, sinon OSRM) : la carte suit les routes
                n_ok, n_line = road_routes.add_roads(vm)
                if n_ok or n_line:
                    print(f"  {name} : {n_ok} trajets tracés par la route" + (f", {n_line} en ligne droite" if n_line else ""), flush=True)
            sea = road_routes.sea_audit(vm)
            if sea:
                warn(f"{name} : ligne droite en pleine mer pour {', '.join(f'{k} ({v})' for k, v in sorted(sea.items()))}")
            elif sea is not None:
                water = road_routes.sea_audit(vm, roads_too=True)
                print(f"  {name} : aucun tracé en mer" + (f" (routes au-dessus de l'eau : ponts ou bord de mer, {sum(water.values())} pts)" if water else ""))
            with open(os.path.join(out, "data", name + ".json"), "w", encoding="utf-8") as f:
                json.dump(vm, f, ensure_ascii=False, separators=(",", ":"))
            # même données, mêmes assets : la page anglaise vit dans en/ et pointe vers ../data et ../assets
            with open(os.path.join(out, name + ".html"), "w", encoding="utf-8") as f:
                f.write(plan_map.page(GALLERY["fr"]["page_title"].format(title=title), data_url=f"data/{name}.json",
                                      assets_prefix="assets/", back_href="./", lang="fr", alt_href=f"en/{name}.html"))
            en_title = texts(name, (title, place, desc, units), "en")[0]
            with open(os.path.join(out, "en", name + ".html"), "w", encoding="utf-8") as f:
                f.write(plan_map.page(GALLERY["en"]["page_title"].format(title=en_title), data_url=f"../data/{name}.json",
                                      assets_prefix="../assets/", back_href="./", lang="en", alt_href=f"../{name}.html"))
            done[name] = vm
            k = vm["kpis"]
            print(f"{name} : {k['allocated']}/{k['submitted']} planifiés ({how})")
    if not done:
        raise RuntimeError("aucun exemple n'a pu être planifié")
    now = datetime.now(timezone.utc)
    for lang in LANGS:
        path = os.path.join(out, "index.html") if lang == "fr" else os.path.join(out, "en", "index.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(gallery(done, lang, sandbox, now))
        print(f"Site ({lang}) : {path}")
    return done


def gallery(done, lang, sandbox, now):
    """Page d'accueil dans une langue : mêmes plans, mêmes liens relatifs (index.html et en/index.html)."""
    T = GALLERY[lang]
    n = lambda x: nf(x, lang)  # noqa: E731
    esc = html.escape

    def tx(name, row):
        return texts(name, row, lang)

    def late_txt(k):
        late = k["late"] or 0
        if lang == "en":
            return f"<b>{late}</b> late"
        return f'<b>{late}</b> retard{"s" if late > 1 else ""}'

    big = []
    for row in VOLUME:
        name = row[0]
        title, place, desc, units = tx(name, row[1:])
        vm = done.get(name)
        if not vm:
            big.append(f'<div class="miss"><b>{esc(title)}</b>{"" if lang == "en" else " "}: {T["missing"]}.</div>')
            continue
        big.append(f'<a class="row" href="{name}.html">{sketch(vm, 400, 260)}<div class="txt">'
                   f'<h3>{esc(title)}</h3><p class="place">{esc(place)}</p><p class="desc">{esc(desc)}</p>'
                   f'<dl class="kp">{kpi_block(vm, lang, units)}</dl><span class="open">{T["replay"]}</span></div></a>')
    fam_of = {nm: (FAMILIES_EN.get(f, f) if lang == "en" else f) for f, ns in FAMILIES.items() for nm in ns}

    def card(name, title, place, desc, units):
        vm = done[name]
        k = vm["kpis"]
        jobs = units.get("jobs", "jobs" if lang == "en" else "interventions")
        mini = (f'{esc(jobs).capitalize()} scheduled: ' if lang == "en" else f'{esc(jobs).capitalize()} dans le plan : ')
        return (f'<a class="card" data-f="{esc(fam_of.get(name, ""))}" href="{name}.html">{sketch(vm, 150, 110, pad=10)}<div>'
                f'<h3>{esc(title)}</h3><p>{esc(place)}. {esc(desc)}</p><span class="mini">{mini}'
                f'<b>{n(k["allocated"])}/{n(k["submitted"])}</b>, <b>{n(k["km"])} km</b>, {late_txt(k)}</span></div></a>')
    more = [card(row[0], *tx(row[0], row[1:])) for row in METIERS if row[0] in done]
    present = [f for f, ns in FAMILIES.items() if any(nm in done for nm in ns)]
    chips = [f'<button type="button" aria-pressed="true" data-f="">{T["all"]} <span>{len(more)}</span></button>'] + [
        f'<button type="button" aria-pressed="false" data-f="{esc(FAMILIES_EN.get(f, f) if lang == "en" else f)}">'
        f'{esc(FAMILIES_EN.get(f, f) if lang == "en" else f)} <span>{sum(1 for nm in FAMILIES[f] if nm in done)}</span></button>'
        for f in present]
    small = []
    for row in SECTORS:
        name = row[0]
        vm = done.get(name)
        if not vm:
            continue
        title, place, desc, _u = tx(name, row[1:])
        k = vm["kpis"]
        small.append(f'<a class="card" href="{name}.html">{sketch(vm, 150, 110, pad=10)}<div><h3>{esc(title)}</h3>'
                     f'<p>{esc(place)}. {esc(desc)}</p><span class="mini"><b>{k["allocated"]}/{k["submitted"]}</b> '
                     f'{"scheduled" if lang == "en" else "planifiées"}, <b>{n(k["km"])} km</b>, {late_txt(k)}</span></div></a>')

    hero_name = "livraison_paris_800" if "livraison_paris_800" in done else max(done, key=lambda x: done[x]["kpis"]["submitted"])
    hv = done[hero_name]
    hk = hv["kpis"]
    hero_row = next(r for r in VOLUME + METIERS + SECTORS if r[0] == hero_name)
    h_title, h_place, _d, hu = tx(hero_name, hero_row[1:])
    totals = [(n(sum(v["kpis"]["allocated"] for v in done.values())), T["tot_jobs"]),
              (n(sum(v["kpis"]["resources"] for v in done.values())), T["tot_res"]),
              (n(max(v["kpis"]["submitted"] for v in done.values())), T["tot_max"])]
    sim = sandbox or any(v["meta"].get("source") != "api" for v in done.values())
    caption = T["caption"].format(used=hk["used"], what=esc(h_title.split(":")[0].strip().lower()), place=esc(h_place))
    faq = "\n".join(f'      <details{" open" if i == 0 else ""}><summary>{q}</summary>\n        {a}</details>'
                     for i, (q, a) in enumerate(T["faq"]))
    alt_href = "en/" if lang == "fr" else "../"
    alt_lang = "en" if lang == "fr" else "fr"
    page = open(os.path.join(VIEWER, "gallery.html"), encoding="utf-8").read()
    repl = {
        "{{LANG}}": lang,
        "{{ALTERNATE}}": f'<link rel="alternate" hreflang="{alt_lang}" href="{alt_href}">',
        "{{LANG_SWITCH}}": lang_switch(lang, alt_href),
        "{{T_TITLE}}": esc(T["title"]), "{{T_META}}": esc(T["meta"]),
        "{{T_H1}}": T["h1"], "{{T_LEDE}}": T["lede"],
        "{{T_CTA}}": T["cta"].format(short=esc(hu.get("short") or h_title.lower())),
        "{{T_FREE}}": T["free"], "{{T_OPEN_PLAN}}": T["open_plan"],
        "{{T_BIG_H}}": T["big_h"], "{{T_BIG_SUB}}": T["big_sub"],
        "{{T_MORE_H}}": T["more_h"].format(n=len(more)), "{{T_MORE_SUB}}": T["more_sub"],
        "{{T_CHIPS_ARIA}}": T["chips_aria"], "{{T_SMALL_H}}": T["small_h"], "{{T_SMALL_SUB}}": T["small_sub"],
        "{{T_FAQ_H}}": T["faq_h"], "{{T_FAQ_SUB}}": T["faq_sub"], "{{FAQ}}": faq,
        "{{T_FOOTER}}": T["footer"].format(date=stamp(now, lang)), "{{T_CONTACT}}": T["contact"],
        "{{SRC_CLASS}}": " sim" if sim else "",
        "{{SRC_TEXT}}": T["src_sim"] if sim else T["src_api"],
        "{{TOTALS}}": "".join(f"<div><dt>{b}</dt><dd>{a}</dd></div>" for a, b in totals),
        "{{HERO_HREF}}": f"{hero_name}.html",
        "{{HERO_ALT}}": esc(T["alt"].format(used=hk["used"])),
        "{{HERO_CAPTION}}": caption,
        "{{BIG}}": "".join(big), "{{SMALL}}": "".join(small), "{{MORE}}": "".join(more), "{{CHIPS}}": "".join(chips),
        "{{HERO_DATA}}": json.dumps(hero_data(hv), separators=(",", ":")),
    }
    for a, b in repl.items():
        page = page.replace(a, b)
    return page


def main():
    ap = argparse.ArgumentParser(description="Site de démo (GitHub Pages).")
    ap.add_argument("-o", "--out", default="site")
    ap.add_argument("--sandbox", action="store_true", help="plans du simulateur local (aperçu, sans clé)")
    ap.add_argument("--refresh-volume", action="store_true",
                    help="recalcule aussi les grands exemples (~110 000 crédits) même si leur fichier n'a pas changé")
    a = ap.parse_args()
    if not a.sandbox and not os.environ.get("NOMADIA_TEST_API_KEY"):
        print("NOMADIA_TEST_API_KEY absente : utiliser --sandbox pour un aperçu local.")
        return 2
    try:
        build(a.out, a.sandbox, a.refresh_volume)
    except RuntimeError as e:
        print(f"[ERROR] {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
