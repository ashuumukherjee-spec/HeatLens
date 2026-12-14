import ee
import folium
import streamlit as st
import json
from streamlit_folium import st_folium

# Connect to Google Earth Engine
if "service_account_json" in st.secrets:
    service_account_info = json.loads(
        st.secrets["service_account_json"]
    )

    credentials = ee.ServiceAccountCredentials(
        service_account_info["client_email"],
        key_data=json.dumps(service_account_info)
    )

    ee.Initialize(
        credentials,
        project="still-chassis-517208-g7"
    )
else:
    ee.Initialize(project="still-chassis-517208-g7")

# Website configuration
st.set_page_config(
    page_title="HeatLens",
    page_icon="🌍",
    layout="wide"
)

# Remember analysis results
if "analysis" not in st.session_state:
    st.session_state.analysis = None

if "inspection" not in st.session_state:
    st.session_state.inspection = None

if "last_inspected" not in st.session_state:
    st.session_state.last_inspected = None

# Website heading
st.title("HeatLens")
st.subheader("Satellite-Based Urban Heat Analysis")

st.write(
    "Explore land surface temperatures using "
    "real satellite imagery from Google Earth Engine."
)

st.divider()

# Location inputs
with st.container(border=True):

    st.subheader("Explore a Location")

    st.caption(
        "Enter the geographical coordinates of the area "
        "you want to analyse."
    )

    col1, col2 = st.columns(2)

    with col1:
        latitude = st.number_input(
            "Latitude",
            value=17.3850,
            min_value=-90.0,
            max_value=90.0,
            format="%.4f"
        )

    with col2:
        longitude = st.number_input(
            "Longitude",
            value=78.4867,
            min_value=-180.0,
            max_value=180.0,
            format="%.4f"
        )

# Analyse location
if st.button("Analyse Location", type="primary", use_container_width=True):

    st.session_state.inspection = None
    st.session_state.last_inspected = None

    with st.spinner("Retrieving satellite data..."):

        point = ee.Geometry.Point([longitude, latitude])

        landsat = (
            ee.ImageCollection("LANDSAT/LC09/C02/T1_L2")
            .filterBounds(point)
            .filterDate("2025-01-01", "2026-01-01")
        )

        image_count = landsat.size().getInfo()

        if image_count == 0:
            st.session_state.analysis = {
                "error": "No satellite images found."
            }

        else:

            def prepare_temperature(image):

                qa = image.select("QA_PIXEL")

                clear = (
                    qa.bitwiseAnd(1 << 2).eq(0)
                    .And(qa.bitwiseAnd(1 << 3).eq(0))
                    .And(qa.bitwiseAnd(1 << 4).eq(0))
                )

                temperature = (
                    image.select("ST_B10")
                    .multiply(0.00341802)
                    .add(149.0)
                    .subtract(273.15)
                )

                return temperature.updateMask(clear).rename("LST_C")

            temperature_images = landsat.map(prepare_temperature)
            average_temperature = temperature_images.mean()

            result = average_temperature.reduceRegion(
                reducer=ee.Reducer.mean(),
                geometry=point,
                scale=30,
                maxPixels=1000000000
            ).get("LST_C").getInfo()

            if result is not None:

                map_id = average_temperature.getMapId({
                    "min": 20,
                    "max": 50,
                    "palette": [
                        "0000ff",
                        "00ffff",
                        "00ff00",
                        "ffff00",
                        "ff9900",
                        "ff0000"
                    ]
                })

                st.session_state.analysis = {
                    "temperature": result,
                    "image_count": image_count,
                    "latitude": latitude,
                    "longitude": longitude,
                    "tile_url": map_id["tile_fetcher"].url_format
                }

            else:
                st.session_state.analysis = {
                    "error": "No clear satellite temperature data available."
                }

# Display saved analysis
if st.session_state.analysis is not None:

    analysis = st.session_state.analysis

    if "error" in analysis:

        st.warning(analysis["error"])

    else:

        with st.container(border=True):

            st.caption("ANALYSIS RESULT")

            st.subheader("Average Land Surface Temperature")

            st.metric(
                label="Average Temperature",
                value=f"{analysis['temperature']:.2f} °C"
            )

            col1, col2 = st.columns(2)

            with col1:
                st.caption("Satellite Images Analysed")
                st.write(f"**{analysis['image_count']}**")

            with col2:
                st.caption("Measurement Type")
                st.write("**Land Surface Temperature**")

        heat_map = folium.Map(
            location=[
                analysis["latitude"],
                analysis["longitude"]
            ],
            zoom_start=11
        )

        visualisation = {
            "min": 20,
            "max": 50,
            "palette": [
                "0000ff",
                "00ffff",
                "00ff00",
                "ffff00",
                "ff9900",
                "ff0000"
            ]
        }

        tile_url = analysis["tile_url"]

        folium.TileLayer(
            tiles=tile_url,
            attr="Google Earth Engine",
            name="Land Surface Temperature"
        ).add_to(heat_map)

        # Add temperature colour legend
        legend_html = """
        <div style="
            position: fixed;
            bottom: 35px;
            left: 45px;
            width: 245px;
            background-color: white;
            border: 2px solid grey;
            border-radius: 8px;
            padding: 12px;
            z-index: 9999;
            font-size: 13px;
            color: black;
        ">
            <b>Land Surface Temperature (°C)</b>

            <div style="
                height: 15px;
                margin-top: 10px;
                background: linear-gradient(
                    to right,
                    blue,
                    cyan,
                    lime,
                    yellow,
                    orange,
                    red
                );
                border: 1px solid #777;
            "></div>

            <div style="
                display: flex;
                justify-content: space-between;
                margin-top: 5px;
            ">
                <span>20°C</span>
                <span>30°C</span>
                <span>40°C</span>
                <span>50°C</span>
            </div>
        </div>
        """

        heat_map.get_root().html.add_child(
            folium.Element(legend_html)
        )

        folium.Marker(
            [
                analysis["latitude"],
                analysis["longitude"]
            ],
            popup=f"Average LST: {analysis['temperature']:.2f} °C"
        ).add_to(heat_map)
        # Show marker for inspected location
        if (
                st.session_state.inspection is not None
                and "error" not in st.session_state.inspection
        ):

            inspection = st.session_state.inspection

            folium.Marker(
                [
                    inspection["latitude"],
                    inspection["longitude"]
                ],
                popup=f"Inspected LST: {inspection['temperature']:.2f} °C",
                tooltip="Inspected Location",
                icon=folium.Icon(color="purple", icon="info-sign")
            ).add_to(heat_map)

        folium.LayerControl().add_to(heat_map)

        st.subheader("Satellite Heat Map")

        st.caption(
            "Click anywhere on the map to inspect "
            "the land surface temperature at that location."
        )

        map_data = st_folium(
            heat_map,
            width=1100,
            height=600,
            key="heat_map",
            returned_objects=["last_clicked"]
        )
        st.subheader("Understanding the Colour Scale")

        st.write(
            "The heat map uses colours to represent land surface "
            "temperature, ranging from 20°C to 50°C. "
            "Blue and cyan indicate lower temperatures, green "
            "indicates moderate temperatures, yellow and orange "
            "represent warmer areas, and red indicates higher "
            "temperatures. These measurements represent land "
            "surface temperature, not air temperature."
        )

        # Inspect temperature when the user clicks the map
        if map_data and map_data.get("last_clicked"):

            clicked_lat = map_data["last_clicked"]["lat"]
            clicked_lon = map_data["last_clicked"]["lng"]

            clicked_key = (
                round(clicked_lat, 5),
                round(clicked_lon, 5)
            )

            if clicked_key != st.session_state.last_inspected:

                with st.spinner("Inspecting temperature at this location..."):

                    clicked_point = ee.Geometry.Point([
                        clicked_lon,
                        clicked_lat
                    ])

                    clicked_landsat = (
                        ee.ImageCollection("LANDSAT/LC09/C02/T1_L2")
                        .filterBounds(clicked_point)
                        .filterDate("2025-01-01", "2026-01-01")
                    )


                    def prepare_clicked_temperature(image):

                        qa = image.select("QA_PIXEL")

                        clear = (
                            qa.bitwiseAnd(1 << 2).eq(0)
                            .And(qa.bitwiseAnd(1 << 3).eq(0))
                            .And(qa.bitwiseAnd(1 << 4).eq(0))
                        )

                        temperature = (
                            image.select("ST_B10")
                            .multiply(0.00341802)
                            .add(149.0)
                            .subtract(273.15)
                        )

                        return temperature.updateMask(clear).rename("LST_C")


                    clicked_images = clicked_landsat.map(
                        prepare_clicked_temperature
                    )

                    clicked_average = clicked_images.mean()

                    inspected_temperature = clicked_average.reduceRegion(
                        reducer=ee.Reducer.mean(),
                        geometry=clicked_point,
                        scale=30,
                        maxPixels=1000000000
                    ).get("LST_C").getInfo()

                    st.session_state.last_inspected = clicked_key

                    if inspected_temperature is not None:

                        st.session_state.inspection = {
                            "temperature": inspected_temperature,
                            "latitude": clicked_lat,
                            "longitude": clicked_lon
                        }

                    else:
                        st.session_state.inspection = {
                            "error": "No clear satellite temperature data at this point."
                        }
                st.rerun()

        # Display inspection result
        if st.session_state.inspection is not None:

            inspection = st.session_state.inspection

            st.subheader("Temperature Inspection")

            if "error" in inspection:

                st.warning(inspection["error"])

            else:

                st.metric(
                    "Inspected Land Surface Temperature",
                    f"{inspection['temperature']:.2f} °C"
                )

                st.write(
                    f"Latitude: {inspection['latitude']:.5f} | "
                    f"Longitude: {inspection['longitude']:.5f}"
                )

    # About HeatLens
st.divider()

st.subheader("About HeatLens")

st.write(
    "HeatLens is an interactive, satellite-based urban heat "
    "analysis application that allows users to explore land "
    "surface temperatures across different geographical locations. "
    "Using Landsat 9 satellite imagery through Google Earth Engine, "
    "it retrieves temperature data and displays it on an interactive "
    "heat map, helping users identify variations in surface "
    "temperature across an area."
)
# How temperature is calculated
st.subheader("How Is Temperature Calculated?")

st.write(
    "HeatLens uses the ST_B10 thermal band from Landsat 9 satellite imagery "
    "to obtain land surface temperature. The satellite data is stored as "
    "scaled values, which must be converted into Kelvin and then Celsius."
)
st.latex(
    r"T(°C) = (ST\_B10 \times 0.00341802 + 149.0) - 273.15"
)

st.write(
    "The scale factor (0.00341802) and offset (149.0) convert the "
    "original satellite values into Kelvin. Subtracting 273.15 "
    "converts Kelvin into degrees Celsius. This allows HeatLens "
    "to display land surface temperatures in °C."
)
# Why land surface temperature matters
st.subheader("Why Does Land Surface Temperature Matter?")

st.write(
    "Urban areas contain surfaces such as roads, rooftops and "
    "pavements that absorb and retain heat. These surfaces can "
    "reach different temperatures compared to parks, vegetation "
    "and other green spaces. Measuring land surface temperature "
    "helps identify variations in heat across a city and locate "
    "potential urban heat hotspots. HeatLens makes these patterns "
    "easier to understand through satellite-based temperature "
    "measurements and an interactive heat map."
)
# Data source and date range
st.subheader("Data Source and Date Range")

st.write(
    "HeatLens uses Landsat 9 Collection 2 Tier 1 Level-2 "
    "satellite imagery, accessed through Google Earth Engine. "
    "The analysis uses images collected between 1 January 2025 "
    "and 31 December 2025. The satellite data is processed to "
    "calculate average land surface temperatures for the "
    "selected location."
)
