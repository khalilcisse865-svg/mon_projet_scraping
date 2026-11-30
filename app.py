import os
import re
import glob
import time
import sqlite3
import requests
import pandas as pd
import streamlit as st
from bs4 import BeautifulSoup as bs
import streamlit.components.v1 as components

# ==============================================================================
# CONFIGURATION DE LA PAGE
# ==============================================================================
st.set_page_config(
    page_title="Projet Data Collection — Ibrahima Cisse",
    page_icon="📊",
    layout="wide"
)

st.title("📊 Plateforme Multi-Sources de Collecte & Analyse de Données")
st.caption("Réalisé par **Ibrahima Cisse** — Licence Big Data (DIT) | Sources : Books to Scrape, Gaaraas Dakar Auto, ANACIM & Web Scraper")

# ==============================================================================
# FONCTIONS DE SCRAPING MULTI-PAGES EN DIRECT
# ==============================================================================
MARQUES_CONNUES = [
    "Land Rover", "Mercedes-Benz", "Mercedes‒Benz", "Alfa Romeo", "Aston Martin",
    "Toyota", "Peugeot", "Renault", "Citroen", "Citroën", "Nissan", "Hyundai",
    "Kia", "Volkswagen", "BMW", "Audi", "Ford", "Honda", "Mazda", "Mitsubishi",
    "Suzuki", "Jeep", "Chevrolet", "Dacia", "Fiat", "Opel", "Volvo", "Lexus",
    "Porsche", "Land", "Range Rover", "SsangYong", "Skoda", "Infiniti", "Subaru"
]

REGIONS_SENEGAL = [
    "Dakar", "Thiès", "Thies", "Saint-Louis", "Mbour", "Kaolack",
    "Diourbel", "Louga", "Tambacounda", "Kolda", "Matam",
    "Fatick", "Kaffrine", "Kédougou", "Sédhiou", "Ziguinchor"
]

def scraper_books_live(nb_pages, progress_bar):
    """Scrape nb_pages de Books to Scrape et retourne un DataFrame nettoyé."""
    mapping_notes = {'One': 1, 'Two': 2, 'Three': 3, 'Four': 4, 'Five': 5}
    data_books = []

    for index_page in range(1, nb_pages + 1):
        url_page = f"https://books.toscrape.com/catalogue/page-{index_page}.html"
        resp = requests.get(url_page, timeout=15)
        if resp.status_code != 200:
            break

        soup_page = bs(resp.content, "html.parser")
        containers = soup_page.find_all("li", "col-xs-6 col-sm-4 col-md-3 col-lg-3")

        for container in containers:
            try:
                url_livre = "https://books.toscrape.com/catalogue/" + container.find("a")["href"]
                soup_livre = bs(requests.get(url_livre, timeout=15).content, "html.parser")

                title = soup_livre.find("h1").text.strip()
                price = float(soup_livre.find("p", "price_color").text.strip("£Â"))
                gen_info = soup_livre.find("p", "instock availability").text.strip().split()
                instock = " ".join(gen_info[:2])
                number_product = int(gen_info[2].strip("("))

                note_tag = soup_livre.find("p", "star-rating")
                note_texte = next(c for c in note_tag["class"] if c != "star-rating")
                note = mapping_notes.get(note_texte, 0)

                table_rows = soup_livre.find("table", "table table-striped").find_all("tr")
                infos_table = {row.find("th").text.strip(): row.find("td").text.strip() for row in table_rows}

                nombre_reviews = int(infos_table.get("Number of reviews", 0))
                desc_header = soup_livre.find("div", id="product_description")
                desc_tag = desc_header.find_next_sibling("p") if desc_header else None
                description = desc_tag.text.strip() if desc_tag else None
                product_type = infos_table.get("Product Type")
                tax = float(infos_table.get("Tax", "0").strip("£Â"))

                data_books.append({
                    "title": title,
                    "price": price,
                    "instock": instock,
                    "number_product": number_product,
                    "note": note,
                    "nombre_reviews": nombre_reviews,
                    "description": description,
                    "product_type": product_type,
                    "tax": tax
                })
            except Exception:
                pass

        progress_bar.progress(index_page / nb_pages)

    return pd.DataFrame(data_books)

def parser_carte_gaaraas(texte):
    """Extrait V1 à V7 depuis le texte brut d'une annonce Gaaraas."""
    lignes = [l.strip() for l in texte.split("\n") if l.strip()]
    premiere_ligne = lignes[0] if lignes else ""

    match_annee = re.search(r"\b(19[7-9]\d|20[0-2]\d)\b", premiere_ligne + " " + texte)
    annee = int(match_annee.group(1)) if match_annee else None

    marque, modele = None, None
    titre_sans_annee = re.sub(r"\b(19[7-9]\d|20[0-2]\d)\b", "", premiere_ligne).strip(" .-–—")
    titre_sans_annee = re.split(
        r"\b(Dakar|Thiès|Thies|Saint-Louis|Mbour|Saly|Kaolack|Ziguinchor|CFA)\b",
        titre_sans_annee
    )[0].strip(" .-–—")

    for m in sorted(MARQUES_CONNUES, key=len, reverse=True):
        if re.search(rf"\b{re.escape(m)}\b", titre_sans_annee, flags=re.IGNORECASE):
            marque = "Mercedes-Benz" if "Mercedes" in m else ("Citroën" if m.lower() in ["citroen", "citroën"] else m)
            reste = re.sub(rf"\b{re.escape(m)}\b", "", titre_sans_annee, flags=re.IGNORECASE).strip(" .-–—")
            modele = reste if reste else None
            break

    if not marque and titre_sans_annee:
        mots = titre_sans_annee.split()
        marque = mots[0]
        modele = " ".join(mots[1:]) if len(mots) > 1 else None

    prix = None
    match_cfa = re.search(r"(?:CFA|FCFA)\s*([0-9][0-9\s.,]*)", texte, flags=re.IGNORECASE)
    if match_cfa:
        chiffres = re.sub(r"[^0-9]", "", match_cfa.group(1))
        if chiffres:
            prix = int(chiffres)

    kilometrage = None
    match_km = re.search(r"([0-9][0-9\s.,]*)\s*km\b", texte, flags=re.IGNORECASE)
    if match_km:
        chiffres_km = re.sub(r"[^0-9]", "", match_km.group(1))
        if chiffres_km:
            kilometrage = int(chiffres_km)

    boite_vitesses = None
    if re.search(r"\bautomatique\b|\bauto\b|\bbva\b", texte, flags=re.IGNORECASE):
        boite_vitesses = "Automatique"
    elif re.search(r"\bmanuelle\b|\bmanuel\b|\bbvm\b", texte, flags=re.IGNORECASE):
        boite_vitesses = "Manuelle"

    region = None
    for r in REGIONS_SENEGAL:
        if re.search(rf"\b{re.escape(r)}\b", texte, flags=re.IGNORECASE):
            region = "Thiès" if r.lower() in ["thiès", "thies"] else r.capitalize()
            break

    return {
        "marque": marque,
        "modele": modele,
        "annee": annee,
        "prix": prix,
        "kilometrage": kilometrage,
        "boite_vitesses": boite_vitesses,
        "region": region
    }

def scraper_gaaraas_live(nb_pages, progress_bar):
    """Scrape nb_pages de Gaaraas Dakar Auto (via Selenium si disponible, sinon repli HTTP)."""
    data_gaaraas = []
    driver = None

    try:
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        options = webdriver.ChromeOptions()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
        driver = webdriver.Chrome(options=options)
    except Exception:
        driver = None

    for index_page in range(1, nb_pages + 1):
        url = f"https://www.gaaraas.com/fr/users/dakar-auto?page={index_page}"
        textes_cartes = []

        if driver is not None:
            driver.get(url)
            time.sleep(2)
            els = driver.find_elements(
                By.XPATH,
                "//a[contains(., 'CFA')] | //div[contains(@class, 'card') and contains(., 'CFA')] | //article[contains(., 'CFA')]"
            )
            textes_cartes = [el.text.strip() for el in els if len(el.text.strip().split("\n")) >= 2]
        else:
            headers = {"User-Agent": "Mozilla/5.0"}
            resp = requests.get(url, headers=headers, timeout=15)
            soup = bs(resp.content, "html.parser")
            for tag in soup.find_all(["a", "article", "div"]):
                txt = tag.get_text("\n", strip=True)
                if "CFA" in txt and 2 <= len(txt.split("\n")) <= 12:
                    textes_cartes.append(txt)

        if not textes_cartes:
            progress_bar.progress(1.0)
            break

        for txt in textes_cartes:
            dic = parser_carte_gaaraas(txt)
            if dic["marque"] and dic["prix"]:
                data_gaaraas.append(dic)

        progress_bar.progress(index_page / nb_pages)

    if driver is not None:
        driver.quit()

    df_res = pd.DataFrame(data_gaaraas)
    if not df_res.empty:
        mots_parasites = ["VENDRE", "PRIX", "KILOMÉTRAGE", "KILOMETRAGE", "N/A", "PUBLIÉ", "PUBLIE", "CFA", "FCFA"]
        df_res = df_res[~df_res["marque"].astype(str).str.upper().isin(mots_parasites)]
        df_res = df_res.drop_duplicates().reset_index(drop=True)
    return df_res

# ==============================================================================
# CHARGEMENT DES DONNÉES DEPUIS SQLITE
# ==============================================================================
@st.cache_data
def charger_donnees():
    df_books = pd.DataFrame()
    df_garage = pd.DataFrame()
    df_clim = pd.DataFrame()

    if os.path.exists("projet_data_collection.db"):
        conn = sqlite3.connect("projet_data_collection.db")
        tables = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table';", conn)["name"].tolist()
        if "books_toscrape" in tables:
            df_books = pd.read_sql_query("SELECT * FROM books_toscrape", conn)
        if "gaaraas_annonces" in tables:
            df_garage = pd.read_sql_query("SELECT * FROM gaaraas_annonces", conn)
        if "bulletins_climatologiques" in tables:
            df_clim = pd.read_sql_query("SELECT * FROM bulletins_climatologiques", conn)
        conn.close()

    if df_clim.empty and os.path.exists("bulletins_climatologiques_nettoye.csv"):
        df_clim = pd.read_csv("bulletins_climatologiques_nettoye.csv")

    if not df_garage.empty:
        df_garage = df_garage.dropna(subset=["marque", "prix"]).copy()
        mots_parasites = ["VENDRE", "PRIX", "KILOMÉTRAGE", "KILOMETRAGE", "N/A", "PUBLIÉ", "PUBLIE", "CFA", "FCFA"]
        df_garage = df_garage[~df_garage["marque"].astype(str).str.upper().isin(mots_parasites)]
        df_garage["annee"] = pd.to_numeric(df_garage["annee"], errors="coerce")
        df_garage["prix"] = pd.to_numeric(df_garage["prix"], errors="coerce")
        df_garage["kilometrage"] = pd.to_numeric(df_garage["kilometrage"], errors="coerce")

    return df_books, df_garage, df_clim

df_books, df_garage, df_clim = charger_donnees()

# ==============================================================================
# NAVIGATION PAR ONGLETS
# ==============================================================================
tab0, tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🏠 Vue d'ensemble",
    "🕷️ Scraping en direct",
    "📚 Books to Scrape",
    "🚗 Gaaraas (Dakar Auto)",
    "🌡️ Climatologie (ANACIM)",
    "📥 Données Brutes (Web Scraper)",
    "📝 Évaluation de l'application"
])

# ------------------------------------------------------------------------------
# ONGLET 0 : VUE D'ENSEMBLE
# ------------------------------------------------------------------------------
with tab0:
    st.subheader("Synthèse des données collectées")
    c1, c2, c3 = st.columns(3)
    c1.metric("📚 Books to Scrape", f"{len(df_books)} livres", "Catalogue en ligne")
    c2.metric("🚗 Gaaraas Dakar Auto", f"{len(df_garage)} annonces", "Selenium")
    c3.metric("🌡️ Bulletins ANACIM", f"{len(df_clim)} relevés", "pdfplumber (11 PDF)")

    st.markdown("---")
    st.markdown("""
    ### Fonctionnalités de l'application
    * **🕷️ Scraping en direct :** Collecte multi-pages à la demande sur *Books to Scrape* et *Gaaraas Dakar Auto* avec mise à jour SQLite.
    * **📊 Dashboards interactifs :** Exploration filtrée, indicateurs clés et graphiques sur les données nettoyées.
    * **📥 Données Brutes (Web Scraper) :** Téléchargement direct des fichiers CSV non nettoyés issus de l'extension Chrome *Web Scraper*.
    * **📝 Évaluation :** Accès intégré aux formulaires **KoboToolbox** et **Google Forms**.
    """)

# ------------------------------------------------------------------------------
# ONGLET 1 : SCRAPING MULTI-PAGES EN DIRECT
# ------------------------------------------------------------------------------
with tab1:
    st.subheader("🕷️ Collecte Multi-Pages en Direct")
    st.write("Lancez un scraping sur plusieurs pages directement depuis l'interface web :")

    col_s1, col_s2 = st.columns(2)
    with col_s1:
        source_choix = st.selectbox(
            "Choisir la source à scraper :",
            ["📚 Books to Scrape", "🚗 Gaaraas (Dakar Auto)"]
        )
    with col_s2:
        max_p = 50 if "Books" in source_choix else 15
        nb_pages_scrape = st.slider("Nombre de pages à scraper :", min_value=1, max_value=max_p, value=2)

    enregistrer_db = st.checkbox("Mettre à jour la base SQLite (`projet_data_collection.db`) après le scraping", value=False)

    if st.button("🚀 Lancer le scraping multi-pages", type="primary"):
        barre = st.progress(0)
        with st.spinner(f"Scraping de {nb_pages_scrape} page(s) sur {source_choix} en cours..."):
            if "Books" in source_choix:
                df_live = scraper_books_live(nb_pages_scrape, barre)
                table_cible = "books_toscrape"
                nom_csv = f"books_live_{nb_pages_scrape}_pages.csv"
            else:
                df_live = scraper_gaaraas_live(nb_pages_scrape, barre)
                table_cible = "gaaraas_annonces"
                nom_csv = f"gaaraas_live_{nb_pages_scrape}_pages.csv"

        if df_live.empty:
            st.warning("Aucune donnée n'a pu être extraite sur cette requête.")
        else:
            st.success(f"✅ Scraping terminé : **{len(df_live)} enregistrements** collectés sur {nb_pages_scrape} page(s) !")
            if enregistrer_db:
                conn = sqlite3.connect("projet_data_collection.db")
                df_live.to_sql(table_cible, conn, if_exists="replace", index=False)
                conn.close()
                st.cache_data.clear()
                st.info(f"Base SQLite mise à jour (table `{table_cible}`).")

            st.dataframe(df_live, use_container_width=True)
            st.download_button(
                "⬇️ Télécharger les données collectées en direct (CSV)",
                df_live.to_csv(index=False).encode("utf-8"),
                nom_csv,
                "text/csv"
            )

# ------------------------------------------------------------------------------
# ONGLET 2 : BOOKS TO SCRAPE (DASHBOARD)
# ------------------------------------------------------------------------------
with tab2:
    st.subheader("Catalogue Books to Scrape")
    if df_books.empty:
        st.warning("Table `books_toscrape` introuvable. Exécutez la Partie 1 du notebook ou lancez un scraping en direct.")
    else:
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            prix_min, prix_max = float(df_books["price"].min()), float(df_books["price"].max())
            plage_prix = st.slider("Filtrer par prix (£)", prix_min, prix_max, (prix_min, prix_max))
        with col_f2:
            notes_dispo = sorted(df_books["note"].unique().tolist())
            notes_sel = st.multiselect("Filtrer par note (étoiles)", notes_dispo, default=notes_dispo)

        df_b_filtre = df_books[
            (df_books["price"].between(plage_prix[0], plage_prix[1])) &
            (df_books["note"].isin(notes_sel))
        ]

        m1, m2, m3 = st.columns(3)
        m1.metric("Livres affichés", len(df_b_filtre))
        m2.metric("Prix moyen", f"{df_b_filtre['price'].mean():.2f} £" if not df_b_filtre.empty else "N/A")
        m3.metric("Stock cumulé", int(df_b_filtre["number_product"].sum()))

        st.markdown("#### Répartition par note")
        st.bar_chart(df_b_filtre["note"].value_counts().sort_index())

        cols_affichage = [c for c in df_b_filtre.columns if c != "url_image"]
        st.dataframe(df_b_filtre[cols_affichage], use_container_width=True)
        st.download_button(
            "⬇️ Télécharger les livres filtrés et nettoyés (CSV)",
            df_b_filtre[cols_affichage].to_csv(index=False).encode("utf-8"),
            "books_toscrape_filtre.csv",
            "text/csv"
        )

# ------------------------------------------------------------------------------
# ONGLET 3 : GAARAAS / DAKAR AUTO (DASHBOARD)
# ------------------------------------------------------------------------------
with tab3:
    st.subheader("Marché Automobile — Gaaraas (Dakar Auto)")
    if df_garage.empty:
        st.warning("Table `gaaraas_annonces` introuvable. Exécutez la Partie 2 du notebook.")
    else:
        col_g1, col_g2, col_g3 = st.columns(3)
        with col_g1:
            marques = sorted(df_garage["marque"].dropna().unique().tolist())
            marques_sel = st.multiselect("Marque", marques, default=marques[:5] if len(marques) > 5 else marques)
        with col_g2:
            boites = sorted(df_garage["boite_vitesses"].dropna().unique().tolist())
            boites_sel = st.multiselect("Boîte de vitesses", boites, default=boites)
        with col_g3:
            annees_valides = df_garage["annee"].dropna()
            if not annees_valides.empty:
                an_min, an_max = int(annees_valides.min()), int(annees_valides.max())
                plage_an = st.slider("Année du véhicule", an_min, an_max, (an_min, an_max))
            else:
                plage_an = None

        df_g_filtre = df_garage[df_garage["marque"].isin(marques_sel if marques_sel else marques)]
        if plage_an is not None:
            df_g_filtre = df_g_filtre[
                df_g_filtre["annee"].between(plage_an[0], plage_an[1]) | df_g_filtre["annee"].isna()
            ]
        if boites_sel:
            df_g_filtre = df_g_filtre[
                df_g_filtre["boite_vitesses"].isin(boites_sel) | df_g_filtre["boite_vitesses"].isna()
            ]

        k1, k2, k3 = st.columns(3)
        k1.metric("Annonces retenues", len(df_g_filtre))
        k2.metric("Prix moyen", f"{df_g_filtre['prix'].mean():,.0f} FCFA".replace(",", " ") if not df_g_filtre.empty else "N/A")
        km_moy = df_g_filtre["kilometrage"].mean()
        k3.metric("Kilométrage moyen", f"{km_moy:,.0f} km".replace(",", " ") if pd.notna(km_moy) else "N/A")

        st.markdown("#### Prix moyen par marque (FCFA)")
        if not df_g_filtre.empty:
            prix_par_marque = df_g_filtre.groupby("marque")["prix"].mean().sort_values(ascending=False)
            st.bar_chart(prix_par_marque)

        st.dataframe(df_g_filtre, use_container_width=True)
        st.download_button(
            "⬇️ Télécharger les annonces filtrées et nettoyées (CSV)",
            df_g_filtre.to_csv(index=False).encode("utf-8"),
            "gaaraas_annonces_filtre.csv",
            "text/csv"
        )

# ------------------------------------------------------------------------------
# ONGLET 4 : BULLETINS CLIMATOLOGIQUES (ANACIM)
# ------------------------------------------------------------------------------
with tab4:
    st.subheader("Températures Extrêmes Mensuelles — ANACIM Sénégal")
    if df_clim.empty:
        st.warning("Données climatologiques introuvables. Exécutez la Partie 3 du notebook.")
    else:
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            annees = sorted(df_clim["annee"].unique().tolist())
            annees_sel = st.multiselect("Année", annees, default=annees)
        with col_c2:
            stations = sorted(df_clim["station"].unique().tolist())
            station_sel = st.selectbox("Station météorologique", ["Toutes les stations"] + stations)

        df_c_filtre = df_clim[df_clim["annee"].isin(annees_sel if annees_sel else annees)]
        if station_sel != "Toutes les stations":
            df_c_filtre = df_c_filtre[df_c_filtre["station"] == station_sel]

        s1, s2, s3 = st.columns(3)
        s1.metric("Relevés sélectionnés", len(df_c_filtre))
        s2.metric("Record Max absolu (Tmax Maxmax)", f"{df_c_filtre['tmax_maxmax'].max():.1f} °C" if df_c_filtre["tmax_maxmax"].notna().any() else "N/A")
        s3.metric("Record Min absolu (Tmin Minmin)", f"{df_c_filtre['tmin_minmin'].min():.1f} °C" if df_c_filtre["tmin_minmin"].notna().any() else "N/A")

        st.markdown("#### Évolution mensuelle des extrêmes (°C)")
        if not df_c_filtre.empty:
            evol = (
                df_c_filtre.groupby(["annee", "mois"])[["tmax_maxmax", "tmin_minmin"]]
                .mean()
                .reset_index()
            )
            evol["periode"] = evol["annee"].astype(str) + "-" + evol["mois"].astype(str).str.zfill(2)
            st.line_chart(evol.set_index("periode")[["tmax_maxmax", "tmin_minmin"]])

        st.dataframe(df_c_filtre, use_container_width=True)
        st.download_button(
            "⬇️ Télécharger les relevés climatologiques (CSV)",
            df_c_filtre.to_csv(index=False).encode("utf-8"),
            "anacim_climatologie_filtre.csv",
            "text/csv"
        )

# ------------------------------------------------------------------------------
# ONGLET 5 : DONNÉES BRUTES ISSUES DU SCRAPING NO-CODE (WEB SCRAPER)
# ------------------------------------------------------------------------------
with tab5:
    st.subheader("📥 Données Brutes — Scraping No-Code (Extension Web Scraper)")
    st.info("Téléchargez ici les fichiers CSV bruts (non nettoyés) extraits avec l'extension navigateur **Web Scraper**.")

    fichiers_bruts = sorted(glob.glob("data_raw/*.csv") + glob.glob("*raw*.csv"))

    if not fichiers_bruts:
        st.warning("Aucun fichier CSV brut détecté dans `data_raw/`. Pensez à téléverser votre dossier `data_raw/` sur GitHub.")
    else:
        for i, chemin_csv in enumerate(fichiers_bruts):
            nom_fichier = os.path.basename(chemin_csv)
            st.markdown(f"#### 📄 Fichier brut : `{nom_fichier}`")
            try:
                df_raw = pd.read_csv(chemin_csv)
                st.caption(f"Dimensions brutes : **{df_raw.shape[0]} lignes** × **{df_raw.shape[1]} colonnes** (données non nettoyées)")
                st.dataframe(df_raw.head(20), use_container_width=True)
            except Exception:
                st.caption("Aperçu tabulaire indisponible, téléchargement direct ci-dessous.")

            with open(chemin_csv, "rb") as f_bin:
                st.download_button(
                    label=f"⬇️ Télécharger {nom_fichier} (Brut CSV)",
                    data=f_bin.read(),
                    file_name=nom_fichier,
                    mime="text/csv",
                    key=f"dl_raw_{i}"
                )
            st.markdown("---")

# ------------------------------------------------------------------------------
# ONGLET 6 : ÉVALUATION DE L'APPLICATION (KOBOTOOLBOX & GOOGLE FORMS)
# ------------------------------------------------------------------------------
with tab6:
    st.subheader("📝 Évaluation de l'application web")
    st.write("Votre avis nous aide à améliorer la qualité et l'ergonomie de cette plateforme de données. Choisissez le formulaire ci-dessous :")

    URL_KOBO = "https://ee.kobotoolbox.org/GVXFGg8H"
    URL_GOOGLE_FORM = "https://docs.google.com/forms/d/e/1FAIpQLScHdLNGKfG7AbwKZP8fbNIEEUrazqgNf21N-4sQP_iW9wv5gQ/viewform?usp=dialog?embedded=true"

    choix_form = st.radio(
        "Sélectionnez l'outil d'évaluation :",
        ["📋 Formulaire KoboToolbox", "📊 Formulaire Google Forms"],
        horizontal=True
    )

    if choix_form == "📋 Formulaire KoboToolbox":
        st.link_button("↗️ Ouvrir le formulaire KoboToolbox dans un nouvel onglet", URL_KOBO)
        components.iframe(URL_KOBO, height=650, scrolling=True)
    else:
        st.link_button("↗️ Ouvrir le Google Form dans un nouvel onglet", URL_GOOGLE_FORM.replace("?embedded=true", ""))
        components.iframe(URL_GOOGLE_FORM, height=650, scrolling=True)