<img src="igeat_ulb/logo_gravitr.png" alt="gravitR" width="100" align="right">

# IGEAT-ULB — Gravity-based accessibility modelling in QGIS

The **IGEAT-ULB** plugin lets you run gravitR models directly in QGIS without installing R.

gravitR implements gravity-based allocation models using the Furness convergence algorithm to estimate interactions between demand locations and service providers. The package is particularly suited to the study of accessibility to public services and collective amenities, including childcare, education, healthcare, and sports facilities.

By combining distance-decay effects with capacity constraints and competition between users, gravitR produces accessibility indicators that can be used to measure spatial inequalities in access to services and facilities. These indicators reflect both proximity and service saturation, providing a more realistic assessment of territorial equity and supporting evidence-based planning and policy making.

## Installation

1. Download [igeat-ulb-1.0.zip](https://github.com/ULB-IGEAT/ULB-IGEAT-QGIS-PLUGIN/releases/download/v1.0/igeat-ulb-1.0.zip).
2. In QGIS, go to **Plugins → Manage and Install Plugins → Install from ZIP** and select the ZIP file without extracting it.

Requires **QGIS 3.40 or later in the 3.x series**.

## Usage

1. Open **Plugins → IGEAT-ULB** and select the gravity model tool.
2. Select the supply and demand point layers and the corresponding quantity fields. Alternatively, use the button at the top of the window to load the Brussels childcare example.
3. Review the parameters and click **Run**.

## Results

The plugin adds two point layers to QGIS. Both attribute tables include the estimated mean distance to access services, in metres (`gr_mean_m`).

- **Supply** — For each facility, the model estimates how far users travel on average to reach it. Red circle area is proportional to capacity.
- **Demand** — For each demand location, the model estimates how far users travel on average to access services. Circle area is proportional to demand. Colour shows mean distance, from yellow for short distances to purple for long distances.

The flow table, detailing the estimated flows and distances between each supply and demand location, is available as an optional output.

## Development

The plugin implements the algorithm from the [gravitR R package](https://github.com/ULB-IGEAT/gravitr) by Hugo Perilleux and Pierre Marissal (IGEAT, Université libre de Bruxelles). The Python implementation and QGIS interface were developed with assistance from ChatGPT.

[Licence et crédits](NOTICE)
