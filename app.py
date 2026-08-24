import streamlit as st
import pandas as pd
import requests
import math
from streamlit_gsheets import GSheetsConnection

st.set_page_config(page_title="🎸 C-Dog's Vinyl Vault", layout="wide")


# --- DATABASE CONNECTION ---
conn = st.connection("gsheets", type=GSheetsConnection)

def load_inventory():
    return conn.read(worksheet="Corey", ttl=0)

def save_inventory(df):
    columns_to_save = ['Title', 'Artist', 'Sort_Artist', 'Year', 'Genre', 'Cover_URL', 'Tracks']
    existing_cols = [col for col in columns_to_save if col in df.columns]
    conn.update(worksheet="Corey", data=df[existing_cols])

# --- HELPER LOGIC ---
def get_decade(year):
    try:
        y = int(year)
        return f"{math.floor(y / 10) * 10}s"
    except (ValueError, TypeError):
        return "Unknown"

# --- DISCOGS API INTEGRATION ---
DISCOGS_TOKEN = st.secrets.get("DISCOGS_TOKEN", "")
HEADERS = {
    "Authorization": f"Discogs token={DISCOGS_TOKEN}",
    "User-Agent": "JacksonsVinylVault/1.0"
}

def search_discogs_api(query):
    """Searches Discogs specifically for vinyl releases."""
    if not DISCOGS_TOKEN:
        st.error("Missing Discogs Token! Please add DISCOGS_TOKEN to your secrets.toml")
        return []
        
    url = f"https://api.discogs.com/database/search?q={requests.utils.quote(query)}&type=release&format=vinyl&per_page=10"
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            return response.json().get("results", [])
    except Exception as e:
        st.error(f"Error connecting to Discogs API: {e}")
    return []

def fetch_discogs_tracks(release_id):
    """Fetches the detailed tracklist for a specific Discogs release ID."""
    url = f"https://api.discogs.com/releases/{release_id}"
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            data = response.json()
            tracklist = data.get("tracklist", [])
            # Only keep actual tracks, ignoring headers/dividers
            tracks = [t.get("title") for t in tracklist if t.get("type_") == "track"]
            return tracks
    except Exception as e:
        st.error(f"Error fetching tracklist: {e}")
    return []

@st.cache_data(show_spinner=False, ttl=86400)
def fetch_image_bytes(url):
    """Fetches image data using auth token and caches it to avoid rate limits."""
    if not url or "placeholder" in url:
        return "https://via.placeholder.com/300?text=No+Cover"
    try:
        r = requests.get(url, headers=HEADERS)
        if r.status_code == 200:
            return r.content
    except:
        pass
    return "https://via.placeholder.com/300?text=No+Cover"

# --- STREAMLIT UI ---
st.title("🎸 C-Dog's Vinyl Vault")

# --- SIDEBAR SETUP ---
menu = ["View Collection", "Add New Album"]
choice = st.sidebar.selectbox("Navigation", menu)

if choice == "View Collection":
    try:
        raw_df = load_inventory()
    except Exception as e:
        st.error("Could not connect to Google Sheets. Check your credentials.")
        st.stop()

    if raw_df.empty or len(raw_df.dropna(how='all')) == 0:
        st.info("Your collection is empty. Go to 'Add New Album'.")
    else:
        df = raw_df.dropna(subset=['Title']).copy()
        
        if 'Sort_Artist' not in df.columns:
            df['Sort_Artist'] = df['Artist']
            
        df['Sort_Artist'] = df['Sort_Artist'].replace('', pd.NA).fillna(df['Artist'])
        df['Decade'] = df['Year'].apply(get_decade)
        
        # Setup session state for sidebar controls (Default to Artist A-Z)
        if "search_artist" not in st.session_state:
            st.session_state.search_artist = ""
        if "search_title" not in st.session_state:
            st.session_state.search_title = ""
        if "filter_genre" not in st.session_state:
            st.session_state.filter_genre = "All"
        if "filter_decade" not in st.session_state:
            st.session_state.filter_decade = "All"
        if "sort_by" not in st.session_state:
            st.session_state.sort_by = "Artist (A-Z)"

        def clear_filters():
            st.session_state.search_artist = ""
            st.session_state.search_title = ""
            st.session_state.filter_genre = "All"
            st.session_state.filter_decade = "All"
            st.session_state.sort_by = "Artist (A-Z)"

        # --- SIDEBAR SEARCH, FILTER & SORTING ---
        st.sidebar.markdown("---")
        
        st.sidebar.markdown("### 🔍 Search")
        search_artist = st.sidebar.text_input("Search Artist:", key="search_artist")
        search_title = st.sidebar.text_input("Search Album:", key="search_title")
        
        st.sidebar.markdown("### 🎛️ Filter")
        raw_genres = df['Genre'].dropna().astype(str).str.split(',').explode().str.strip().str.title()
        available_genres = ["All"] + sorted([g for g in raw_genres.unique() if g and g.lower() != 'nan'])
        filter_genre = st.sidebar.selectbox("Filter by Genre:", available_genres, key="filter_genre")
        
        available_decades = ["All"] + sorted([d for d in df['Decade'].unique() if d != "Unknown"])
        if "Unknown" in df['Decade'].unique():
            available_decades.append("Unknown")
        filter_decade = st.sidebar.selectbox("Filter Decade:", available_decades, key="filter_decade")

        st.sidebar.markdown("### ↕️ Sort")
        sort_options = [
            "Artist (A-Z)", 
            "Artist (Z-A)", 
            "Title (A-Z)", 
            "Title (Z-A)",
            "Year (Newest to Oldest)", 
            "Year (Oldest to Newest)",
            "Recently Added"
        ]
        sort_by = st.sidebar.selectbox("Sort By:", sort_options, key="sort_by")
        
        st.sidebar.write("")
        st.sidebar.button("Clear All Filters & Sort", on_click=clear_filters, use_container_width=True)

        # --- APPLY SEARCH & FILTERS ---
        filtered_df = df.copy()
        if search_artist:
            filtered_df = filtered_df[filtered_df['Artist'].astype(str).str.contains(search_artist, case=False, na=False)]
        if search_title:
            filtered_df = filtered_df[filtered_df['Title'].astype(str).str.contains(search_title, case=False, na=False)]
        if filter_genre != "All":
            filtered_df = filtered_df[filtered_df['Genre'].astype(str).str.contains(filter_genre, case=False, na=False)]
        if filter_decade != "All":
            filtered_df = filtered_df[filtered_df['Decade'] == filter_decade]

        # --- APPLY SORTING ---
        if sort_by == "Artist (A-Z)":
            filtered_df = filtered_df.sort_values(by="Sort_Artist", ascending=True)
        elif sort_by == "Artist (Z-A)":
            filtered_df = filtered_df.sort_values(by="Sort_Artist", ascending=False)
        elif sort_by == "Title (A-Z)":
            filtered_df = filtered_df.sort_values(by="Title", ascending=True)
        elif sort_by == "Title (Z-A)":
            filtered_df = filtered_df.sort_values(by="Title", ascending=False)
        elif sort_by == "Year (Newest to Oldest)":
            filtered_df = filtered_df.sort_values(by="Year", ascending=False)
        elif sort_by == "Year (Oldest to Newest)":
            filtered_df = filtered_df.sort_values(by="Year", ascending=True)
        elif sort_by == "Recently Added":
            # Reverses the index so the newest rows (bottom of Google Sheet) show first
            filtered_df = filtered_df.sort_index(ascending=False)

        # --- DISPLAY THE GRID ---
        st.subheader(f"Showing {len(filtered_df)} Albums")
        
        cols_per_row = 3
        
        for i in range(0, len(filtered_df), cols_per_row):
            cols = st.columns(cols_per_row)
            chunk = filtered_df.iloc[i:i + cols_per_row]
            
            for j, (original_index, row) in enumerate(chunk.iterrows()):
                with cols[j]:
                    cover_url = str(row.get('Cover_URL', ''))
                    cover_data = fetch_image_bytes(cover_url)
                    st.image(cover_data, use_container_width=True)
                    
                    st.markdown(f"**{row.get('Title', 'Unknown')}**")
                    st.markdown(f"*{row.get('Artist', 'Unknown')}* ({row.get('Year', '')})")
                    st.caption(f"Genre: {row.get('Genre', '')}")
                    
                    with st.expander("Details & Edit"):
                        new_sort = st.text_input(
                            "Sort Artist As:", 
                            value=str(row.get('Sort_Artist', row.get('Artist', ''))), 
                            key=f"edit_sa_{original_index}"
                        )
                        
                        new_genre = st.text_input(
                            "Edit Genre(s):", 
                            value=str(row.get('Genre', '')), 
                            key=f"edit_g_{original_index}"
                        )
                        
                        if st.button("Save Changes", key=f"save_{original_index}"):
                            df.at[original_index, 'Sort_Artist'] = new_sort
                            df.at[original_index, 'Genre'] = new_genre
                            save_inventory(df)
                            fetch_image_bytes.clear()
                            st.success("Updated!")
                            st.rerun()

                        st.write("---")
                        st.write("**Tracklist:**")
                        track_string = str(row.get('Tracks', ''))
                        if track_string and track_string != 'nan':
                            track_list = track_string.split(" | ")
                            for k, t in enumerate(track_list, 1):
                                st.write(f"{k}. {t}")
                        else:
                            st.write("No track listing available.")
                            
                        st.write("---")
                        if st.button("Delete Album", key=f"del_{original_index}"):
                            df_updated = df.drop(original_index)
                            save_inventory(df_updated)
                            st.rerun()

elif choice == "Add New Album":
    st.subheader("Add an Album via Discogs")
    search_new = st.text_input("Enter Album Name and/or Artist:", placeholder="e.g., Radiohead In Rainbows")
    
    if search_new:
        search_results = search_discogs_api(search_new)
        if not search_results:
            st.warning("No matches found on Discogs.")
        else:
            options = []
            for res in search_results:
                title_full = res.get('title', 'Unknown')
                year = res.get('year', 'Unknown')
                label = f"{title_full} ({year})"
                options.append((label, res))
                
            selected_option = st.selectbox("Matching Results:", options=options, format_func=lambda x: x[0])
            
            if selected_option:
                _, album_data = selected_option
                
                title_full = album_data.get('title', 'Unknown')
                parts = title_full.split(" - ", 1)
                artist = parts[0].strip() if len(parts) > 1 else "Unknown"
                title = parts[1].strip() if len(parts) > 1 else title_full

                year = str(album_data.get('year', 'Unknown'))
                
                genre_list = album_data.get('genre', []) + album_data.get('style', [])
                genre = ", ".join(list(dict.fromkeys(genre_list))[:3])
                
                cover_url = album_data.get('cover_image', '')
                release_id = album_data.get('id')
                
                with st.spinner("Fetching track listing from Discogs..."):
                    tracks = fetch_discogs_tracks(release_id)
                
                st.write("---")
                st.markdown("### Preview Entry")
                p_col1, p_col2 = st.columns([1, 2])
                with p_col1:
                    cover_data = fetch_image_bytes(cover_url)
                    st.image(cover_data, width=250)
                with p_col2:
                    st.markdown(f"**Title:** {title}")
                    st.markdown(f"**Artist:** {artist}")
                    st.markdown(f"**Released:** {year}")
                    
                    edited_sort_artist = st.text_input("Sort Artist As:", value=artist)
                    edited_genre = st.text_input("Genre(s):", value=genre)
                    
                if st.button("Confirm & Add to Collection", type="primary"):
                    df = load_inventory()
                    track_string = " | ".join(tracks)
                    
                    new_record = pd.DataFrame([{
                        "Title": title, 
                        "Artist": artist, 
                        "Sort_Artist": edited_sort_artist,
                        "Year": year, 
                        "Genre": edited_genre, 
                        "Cover_URL": cover_url, 
                        "Tracks": track_string
                    }])
                    
                    df = df.dropna(how='all') 
                    updated_df = pd.concat([df, new_record], ignore_index=True)
                    
                    save_inventory(updated_df)
                    st.success(f"Successfully added '{title}' to your Google Sheet!")	