import dash
from dash import html, dcc, Input, Output, State, callback_context
import dash_bootstrap_components as dbc
import plotly.graph_objs as go
import logging
import pandas as pd
from data_processing import fetch_api_data, process_data, clear_alerts
from chart_config import CHART_PARAMETERS
import csv
from datetime import datetime
import os

# Callbacks
from dash.dependencies import Output, Input, State

logging.basicConfig(level=logging.INFO, filename='dashboard.log', filemode='a',
                    format='%(asctime)s - %(levelname)s - %(message)s')

# Create reports directory if it doesn't exist
if not os.path.exists('reports'):
    os.makedirs('reports')

def get_rule_description(rule):
    """Get description for Nelson rule"""
    rule_descriptions = {
        'Rule1': 'Satu poin lebih dari 3 simpangan baku',
        'Rule2': 'Sembilan poin berurutan pada sisi yang sama dari mean',
        'Rule3': 'Enam poin berurutan semuanya naik atau turun',
        'Rule4': 'Empat belas poin berurutan naik dan turun secara bergantian',
        'Rule5': 'Dua dari tiga poin berurutan lebih dari 2 simpangan baku dari mean dalam arah yang sama',
        'Rule6': 'Empat dari lima poin berurutan lebih dari 1 simpangan baku dari mean dalam arah yang sama',
        'Rule7': 'Empatbelas poin dalam satu baris semuanya ada di antara 1 simpangan baku dari rata-rata di kedua arah.',
        'Rule8': 'Delapan poin berurutan ada, tetapi tidak ada dalam 1 simpangan baku dari mean, dan poin-poin tersebut berada dalam kedua arah dari mean'
    }
    return rule_descriptions.get(rule, 'Unknown Rule')

def save_violation_to_csv(violation):
    """Save violation to CSV report"""
    timestamp = datetime.now().strftime('%Y%m%d')
    filename = f'reports/violations_{timestamp}.csv'
    file_exists = os.path.isfile(filename)
    
    with open(filename, 'a', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['timestamp', 'parameter', 'rule', 'value', 'rule_description'])
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            'timestamp': violation['time'],
            'parameter': violation['title'],
            'rule': violation['rule'],
            'value': violation['value'],
            'rule_description': get_rule_description(violation['rule'])
        })

def create_chart(data, title, time_window):
    import pandas as pd
    import plotly.graph_objs as go
    df = pd.DataFrame(data)
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(text=f"No data available for {title}", 
                        showarrow=False, font=dict(size=16))
        return fig
    if time_window == '10':
        df = df.tail(10)
    fig = go.Figure()
    # Determine unit based on title
    unit = "N" if "piston load" in title.lower() else "kPa"
    yaxis_title = f"Value ({unit})"
    # Main data line
    fig.add_trace(go.Scatter(
        x=df['category'],
        y=df['value'],
        mode='lines+markers',
        name=title,
        line=dict(color='#3498db', width=2),
        marker=dict(size=8, color='#2980b9')
    ))
    # Control limits
    mean = df['value'].mean()
    ucl = df['maxLimit'].iloc[0]
    lcl = df['minLimit'].iloc[0]
    # Add control limits with labels
    for y, name, color in [(ucl, 'UCL', '#e74c3c'), 
                        (mean, 'CL', '#2ecc71'), 
                        (lcl, 'LCL', '#e74c3c')]:
        fig.add_trace(go.Scatter(
            x=[df['category'].iloc[0], df['category'].iloc[-1]],
            y=[y, y],
            mode='lines+text',
            name=name,
            line=dict(color=color, width=2, dash='dash' if name != 'CL' else None),
            text=[f"{name}: {y:.2f} {unit}", ""],
            textposition="top right",
            textfont=dict(color=color)
        ))
    # Add violation markers (x) for any rule violations
    rule_cols = [c for c in df.columns if c.startswith('Rule')]
    if rule_cols:
        violations = df[df[rule_cols].any(axis=1)]
        if not violations.empty:
            fig.add_trace(go.Scatter(
                x=violations['category'],
                y=violations['value'],
                mode='markers+text',
                name='Violation',
                marker=dict(color='#e74c3c', size=12, symbol='x'),
                text=[f"Violation ({', '.join([r for r in rule_cols if violations[r].iloc[i]])})" 
                    for i in range(len(violations))],
                textposition="top center"
            ))
    # Chart layout
    fig.update_layout(
        title=f"{title} Control Chart",
        xaxis=dict(
            title='Time',
            showgrid=True,
            gridcolor='#ecf0f1',
            gridwidth=1,
            showline=True,
            linecolor='#bdc3c7',
            tickformat="%H:%M:%S"
        ),
        yaxis=dict(
            title=yaxis_title,
            showgrid=True,
            gridcolor='#ecf0f1',
            gridwidth=1,
            showline=True,
            linecolor='#bdc3c7'
        ),
        plot_bgcolor='white',
        paper_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=60, r=40, t=80, b=60),
        hovermode='x unified',
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        )
    )
    # Add horizontal lines for control limits
    shapes = []
    for y, color in [(ucl, '#e74c3c'), (mean, '#2ecc71'), (lcl, '#e74c3c')]:
        shapes.append(dict(
            type='line',
            x0=df['category'].iloc[0],
            y0=y,
            x1=df['category'].iloc[-1],
            y1=y,
            line=dict(color=color, width=2, dash='dash' if y != mean else None)
        ))
    # Add vertical lines between data points
    for i in range(len(df)-1):
        shapes.append(dict(
            type='line',
            x0=df['category'].iloc[i],
            y0=min(df['value'].min(), lcl) - (0.1 * mean),
            x1=df['category'].iloc[i],
            y1=max(df['value'].max(), ucl) + (0.1 * mean),
            line=dict(color='#ecf0f1', width=1)
        ))
    fig.update_layout(shapes=shapes)
    return fig

app = dash.Dash(__name__, 
                external_stylesheets=[dbc.themes.BOOTSTRAP],
                suppress_callback_exceptions=True,
                meta_tags=[{'name': 'viewport',
                           'content': 'width=device-width, initial-scale=1.0'}])

# Define layout
def create_layout():
    chart_cards = []
    for i, param in enumerate(CHART_PARAMETERS):
        chart_cards.append(
            dbc.Col([
                dbc.Card([
                    dbc.CardHeader(f"{param} Control Chart", className="bg-dark text-white"),
                    dbc.CardBody([
                        dcc.Graph(id=f'chart-{param.replace(" ", "-").lower()}', config={'displayModeBar': True}, style={'height': '400px'}),
                        dbc.Alert(
                            id=f'popup-alert-{param.replace(" ", "-").lower()}',
                            is_open=False,
                            duration=5000,  # 5 detik
                            color="danger",
                            style={"position": "relative", "marginTop": "10px"}
                        ),
                        dcc.Store(id=f'last-violation-{param.replace(" ", "-").lower()}')
                    ])
                ])
            ], md=6)
        )
    # Group chart cards into rows of 2 columns
    chart_rows = [dbc.Row(chart_cards[i:i+2], className="mb-4") for i in range(0, len(chart_cards), 2)]

    return html.Div([
        # Header Section
        dbc.Container([
            dbc.Row([
                dbc.Col([
                    html.H1("Quality Control Dashboard - DB6", 
                            className="text-center mb-3",
                            style={'color': '#2c3e50'}),
                    html.H5("Real-time Nelson Rules Analysis", 
                            className="text-center text-muted mb-4")
                ], width=12)
            ], className="mt-4")
        ], fluid=True),
        
        # Main Content Container
        dbc.Container(fluid=True, children=[
            # Status and Controls Row
            dbc.Row([
                # Machine Type Status
                dbc.Col([
                    html.Div([
                        html.H6("Current Machine Type", className="mb-2 text-center"),
                        dbc.Card([
                            dbc.CardBody([
                                html.H4(id='machine-type-status', 
                                        className="card-title text-center",
                                        children="Loading...")
                            ])
                        ], color="info", outline=True)
                    ])
                ], md=4, className="mb-3"),
                
                # Time Window Selector
                dbc.Col([
                    html.Div([
                        html.H6("Time Window", className="mb-2 text-center"),
                        dbc.Card([
                            dbc.CardBody([
                                dcc.RadioItems(
                                    id='time-window',
                                    options=[
                                        {'label': 'All Data', 'value': 'all'},
                                        {'label': 'Last 10 Points', 'value': '10'}
                                    ],
                                    value='all',
                                    inline=True,
                                    className="d-flex justify-content-around"
                                )
                            ])
                        ], color="light", outline=True)
                    ])
                ], md=4, className="mb-3", id='time-window-col', style={'display': 'none'}),
                
                # Last Updated
                dbc.Col([
                    html.Div([
                        html.H6("Last Updated", className="mb-2 text-center"),
                        dbc.Card([
                            dbc.CardBody([
                                html.H4(id='last-updated', 
                                        className="card-title text-center",
                                        children="Never")
                            ])
                        ], color="secondary", outline=True)
                    ])
                ], md=4, className="mb-3")
            ], className="mb-4"),
            
            # Control Charts (all parameters)
            *chart_rows,
            
            # Violation History
            dbc.Row([
                dbc.Col([
                    dbc.Card([
                        dbc.CardHeader("Recent Violations History", className="bg-info text-white"),
                        dbc.CardBody([
                            html.Div(id='history-table')
                        ])
                    ])
                ], width=12)
            ]),
            
            # Hidden Components
            dcc.Interval(
                id='interval-component',
                interval=10*1000,  # 10 seconds
                n_intervals=0
            ),
            dcc.Store(id='api-data'),
            dcc.Store(id='alerts-data', data=[]),
            dcc.Store(id='dummy-store')
        ]),
    ], style={'backgroundColor': '#f8f9fa', 'minHeight': '100vh'})

app.layout = create_layout()

callback_outputs = [
    Output('machine-type-status', 'children'),
    Output('last-updated', 'children'),
    Output('time-window-col', 'style'),
]
# Add chart outputs for each parameter
for param in CHART_PARAMETERS:
    callback_outputs.append(Output(f'chart-{param.replace(" ", "-").lower()}', 'figure'))
# Add popup alert outputs and store outputs for each parameter
for param in CHART_PARAMETERS:
    callback_outputs.append(Output(f'popup-alert-{param.replace(" ", "-").lower()}', 'children'))
    callback_outputs.append(Output(f'popup-alert-{param.replace(" ", "-").lower()}', 'is_open'))
    callback_outputs.append(Output(f'last-violation-{param.replace(" ", "-").lower()}', 'data'))
# Add history and alerts-data
callback_outputs.extend([
    Output('history-table', 'children'),
    Output('alerts-data', 'data')
])

@app.callback(
    callback_outputs,
    [Input('interval-component', 'n_intervals'),
     Input('time-window', 'value')],
    [
        *[State(f'last-violation-{param.replace(" ", "-").lower()}', 'data') for param in CHART_PARAMETERS]
    ]
)
def update_dashboard(n, time_window, *last_violation_states):
    result = fetch_api_data()
    if not result:
        empty_fig = go.Figure()
        outputs = ["Error fetching data", "Never", {'display': 'none'}]
        outputs += [empty_fig for _ in CHART_PARAMETERS]
        # Alert outputs: kosongkan
        for _ in CHART_PARAMETERS:
            outputs += [None, False, dash.no_update]
        outputs += [None, []]
        return outputs
    
    current_type = result.get("current_type", "Unknown")
    last_updated = result.get("last_updated", "Never")
    new_alerts = result.get("alerts", [])

    # Save violations to CSV
    for alert in new_alerts:
        save_violation_to_csv(alert)
    
    type_display = current_type
    time_window_style = {'display': 'block'} if current_type == "650 A" else {'display': 'none'}

    # Prepare chart outputs for each parameter
    chart_outputs = []
    alert_outputs = []
    for idx, param in enumerate(CHART_PARAMETERS):
        param_key = param
        data = result.get(param_key, [])
        # Chart
        chart_outputs.append(create_chart(data, param, time_window))
        # Alert logic
        param_alerts = [a for a in new_alerts if a['title'].lower() == param.lower()]
        last_violation_id = last_violation_states[idx] if idx < len(last_violation_states) else None
        if param_alerts:
            latest = param_alerts[-1]
            # Jika violation terbaru berbeda dari yang terakhir ditampilkan, tampilkan popup
            if latest['id'] != last_violation_id:
                alert_children = [
                    html.Strong(f"{latest['rule']} - {get_rule_description(latest['rule'])}"),
                    html.Br(),
                    f"Waktu: {latest['time']} | Value: {latest['value']:.2f}"
                ]
                alert_is_open = True
                new_last_violation = latest['id']
            else:
                alert_children = dash.no_update
                alert_is_open = False
                new_last_violation = last_violation_id
        else:
            alert_children = dash.no_update
            alert_is_open = False
            new_last_violation = last_violation_id
        alert_outputs += [alert_children, alert_is_open, new_last_violation]

    # History table
    if new_alerts:
        history_table = dbc.Table(
            [
                html.Thead(html.Tr([
                    html.Th("Parameter"),
                    html.Th("Rule"),
                    html.Th("Time"),
                    html.Th("Value"),
                    html.Th("Rule Description")
                ])),
                html.Tbody([
                    html.Tr([
                        html.Td(alert['title']),
                        html.Td(alert['rule']),
                        html.Td(alert['time']),
                        html.Td(f"{alert['value']:.2f}"),
                        html.Td(get_rule_description(alert['rule']))
                    ]) for alert in new_alerts[-10:]  # Show last 10 alerts
                ])
            ],
            striped=True,
            bordered=True,
            hover=True,
            responsive=True
        )
    else:
        history_table = dbc.Alert("No violation history", color="info")

    outputs = [type_display, last_updated, time_window_style]
    outputs += chart_outputs
    outputs += alert_outputs
    outputs += [history_table, new_alerts]
    return outputs

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=9893, debug=True)