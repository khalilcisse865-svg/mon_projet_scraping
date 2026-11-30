import os
import sqlite3
import pandas as pd
import streamlit as st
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
st.caption("Réalisé par **Ibrahima Cisse** — Licence Big Data (DIT) | Sources : Books to Scrape, Gaaraas Dakar Auto & ANACIM")

# ==============================================================================
# CHARGEMENT DES DONNÉES DEPUIS SQLITE (AVEC REPLI CSV SI NÉCESSAIRE)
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

    if df_garage.empty and os.path.exists("Gaaraas_Dakar_Auto.db"):
        conn_g = sqlite3.connect("Gaaraas_Dakar_Auto.db")
        tables_g = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table';", conn_g)["name"].tolist()
        if "gaaraas_annonces" in tables_g:
            df_garage = pd.read_sql_query("SELECT * FROM gaaraas_annonces", conn_g)
        conn_g.close()

    if df_clim.empty and os.path.exists("bulletins_climatologiques_nettoye.csv"):
        df_clim = pd.read_csv("bulletins_climatologiques_nettoye.csv")

    # Nettoyage de sécurité sur df_garage (accepte les annonces même si l'année est manquante)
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
tab0, tab1, tab2, tab3, tab4 = st.tabs([
    "🏠 Vue d'ensemble",
    "📚 Books to Scrape",
    "🚗 Gaaraas (Dakar Auto)",
    "🌡️ Climatologie (ANACIM)",
    "📝 Évaluation de l'application"
])

# ------------------------------------------------------------------------------
# ONGLET 0 : VUE D'ENSEMBLE
# ------------------------------------------------------------------------------
with tab0:
    st.subheader("Synthèse des données collectées")
    c1, c2, c3 = st.columns(3)
    c1.metric("📚 Books to Scrape", f"{len(df_books)} livres", "Requests & BeautifulSoup")
    c2.metric("🚗 Gaaraas Dakar Auto", f"{len(df_garage)} annonces", "Selenium")
    c3.metric("🌡️ Bulletins ANACIM", f"{len(df_clim)} relevés", "pdfplumber (11 PDF)")

    st.markdown("---")
    st.markdown("""
    ### Architecture du pipeline ETL
    * **Extraction (Extract) :** Collecte multi-pages statique (`BeautifulSoup`), navigation dynamique (`Selenium`) et extraction tabulaire multi-PDF (`pdfplumber`).
    * **Transformation (Transform) :** Typage numérique, expressions régulières (`re`), harmonisation Unicode (`unicodedata`) et déduplication avec `pandas`.
    * **Chargement (Load) :** Stockage structuré dans **SQLite** et exploitation interactive via **Streamlit**.
    """)

# ------------------------------------------------------------------------------
# ONGLET 1 : BOOKS TO SCRAPE
# ------------------------------------------------------------------------------
with tab1:
    st.subheader("Catalogue Books to Scrape")
    if df_books.empty:
        st.warning("Table `books_toscrape` introuvable. Exécutez la Partie 1 du notebook.")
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
            "⬇️ Télécharger les livres filtrés (CSV)",
            df_b_filtre[cols_affichage].to_csv(index=False).encode("utf-8"),
            "books_toscrape_filtre.csv",
            "text/csv"
        )

# ------------------------------------------------------------------------------
# ONGLET 2 : GAARAAS / DAKAR AUTO
# ------------------------------------------------------------------------------
with tab2:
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
            "⬇️ Télécharger les annonces filtrées (CSV)",
            df_g_filtre.to_csv(index=False).encode("utf-8"),
            "gaaraas_annonces_filtre.csv",
            "text/csv"
        )

# ------------------------------------------------------------------------------
# ONGLET 3 : BULLETINS CLIMATOLOGIQUES (ANACIM)
# ------------------------------------------------------------------------------
with tab3:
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
# ONGLET 4 : ÉVALUATION DE L'APPLICATION (KOBOTOOLBOX & GOOGLE FORMS)
# ------------------------------------------------------------------------------
with tab4:
    st.subheader("📝 Évaluation de l'application web")
    st.write("Votre avis nous aide à améliorer la qualité et l'ergonomie de cette plateforme de données. Choisissez le formulaire ci-dessous :")

    # Remplace ces deux URL par les liens de tes formulaires KoboToolbox et Google Forms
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