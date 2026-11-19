import base64
import io
import os
import sys

# A script named dash.py would otherwise shadow the installed Dash package.
script_directory = os.path.abspath(os.path.dirname(__file__))
sys.path[:] = [
    entry for entry in sys.path
    if os.path.abspath(entry or os.getcwd()) != script_directory
]

import pandas as pd
import plotly.graph_objects as go
from dash import Dash, Input, Output, State, dcc, html


app = Dash(__name__, title="CSV Time-Series Plotter")

# Keep the most recently uploaded CSV in memory so changing dropdown selections
# does not require sending or re-parsing the potentially large file.
uploaded_frames = {}

app.layout = html.Div(
    [
        html.H2("CSV Time-Series Plotter"),
        dcc.Upload(
            id="csv-upload",
            children=html.Div(["Drag and drop a CSV file here, or ", html.B("click to browse")]),
            style={
                "width": "100%",
                "height": "60px",
                "lineHeight": "60px",
                "borderWidth": "1px",
                "borderStyle": "dashed",
                "borderRadius": "5px",
                "textAlign": "center",
                "margin": "10px 0",
            },
            multiple=False,
        ),
        html.Div(id="upload-status", style={"marginBottom": "10px"}),
        dcc.Dropdown(
            id="column-dropdown",
            options=[],
            value=[],
            multi=True,
            placeholder="Upload a CSV, then select columns to plot",
            disabled=True,
        ),
        dcc.Loading(dcc.Graph(id="time-series-graph", figure={"data": [], "layout": {"title": ""}})),
    ],
    style={"maxWidth": "1200px", "margin": "20px auto", "fontFamily": "sans-serif"},
)


def parse_contents(contents, filename):
    if contents is None:
        return None

    content_type, content_string = contents.split(",", 1)
    if not content_type.endswith(";base64"):
        raise ValueError("The uploaded file must be base64 encoded.")

    raw = base64.b64decode(content_string)
    if not filename.lower().endswith(".csv"):
        raise ValueError("Please upload a CSV file.")

    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
            return pd.read_csv(io.StringIO(text))
        except (UnicodeDecodeError, pd.errors.ParserError):
            continue

    # This allows pandas to report an informative final parsing error.
    return pd.read_csv(io.BytesIO(raw))


@app.callback(
    Output("column-dropdown", "options"),
    Output("column-dropdown", "value"),
    Output("column-dropdown", "disabled"),
    Output("upload-status", "children"),
    Input("csv-upload", "contents"),
    State("csv-upload", "filename"),
)
def load_csv(contents, filename):
    if contents is None:
        return [], [], True, ""

    try:
        df = parse_contents(contents, filename)
        if "Date/Time" not in df.columns:
            return [], [], True, "Error: the CSV does not contain a 'Date/Time' column."

        numeric_columns = []
        for column in df.columns:
            if column == "Date/Time":
                continue
            converted = pd.to_numeric(df[column], errors="coerce")
            if converted.notna().any():
                df[column] = converted
                numeric_columns.append(column)

        uploaded_frames.clear()
        uploaded_frames["data"] = df
        options = [{"label": column, "value": column} for column in numeric_columns]

        if not numeric_columns:
            return options, [], True, f"Loaded '{filename}' ({len(df):,} rows), but no numeric columns were found."

        return options, [], False, f"Loaded '{filename}' ({len(df):,} rows). Select columns to plot."
    except Exception as error:
        return [], [], True, f"Error loading '{filename}': {error}"


@app.callback(
    Output("time-series-graph", "figure"),
    Input("column-dropdown", "value"),
    prevent_initial_call=True,
)
def update_plot(selected_columns):
    if not selected_columns or "data" not in uploaded_frames:
        return {"data": [], "layout": {"title": ""}}

    df = uploaded_frames["data"]
    x_values = df["Date/Time"]

    figure = go.Figure()
    for column in selected_columns:
        if column not in df.columns:
            continue
        figure.add_trace(
            go.Scattergl(
                x=x_values,
                y=df[column],
                mode="lines",
                name=column,
                showlegend=True,
            )
        )

    figure.update_layout(
        title="Selected CSV Columns",
        xaxis_title="Date/Time",
        yaxis_title="Value",
        hovermode="x unified",
        margin={"l": 60, "r": 30, "t": 60, "b": 60},
        showlegend=True,
        legend={
            "title": {"text": "Columns"},
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
        },
    )
    return figure


if __name__ == "__main__":
    app.run(debug=True)
