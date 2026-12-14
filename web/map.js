const mapStates = new WeakMap();
const greenScale = [
  [0, "#dfe8e1"],
  [0.4, "#b9cdbd"],
  [0.65, "#719e80"],
  [1, "#246546"],
];

const layerForTrace = {
  "Mapped cafés": "Cafés",
  Offices: "Offices",
  Universities: "Universities",
  "Bus stop mapping": "Public transport",
  "Metro stations": "Public transport",
};

function candidateTrace(rows, options) {
  return {
    type: "scattergl",
    x: rows.map((row) => Number(row.easting_m)),
    y: rows.map((row) => Number(row.northing_m)),
    customdata: rows.map((row) => [String(row.candidate_id), Number(row.final_location_score)]),
    ...options,
  };
}

function mapHeight(element) {
  const height = Number.parseFloat(getComputedStyle(element).height);
  return height > 0 ? height : window.matchMedia("(max-width: 700px)").matches ? 460 : 520;
}

function plotConfig(element, plotly) {
  const config = {
    responsive: true,
    scrollZoom: true,
    displayModeBar: true,
    displaylogo: false,
    doubleClick: "reset",
    modeBarButtonsToRemove: ["zoom2d", "pan2d", "select2d", "lasso2d", "autoScale2d", "toImage"],
  };
  if (typeof element.requestFullscreen === "function" && plotly.Icons.autoscale) {
    config.modeBarButtonsToAdd = [{
      name: "Fullscreen",
      icon: plotly.Icons.autoscale,
      click: () => {
        const change = document.fullscreenElement === element
          ? document.exitFullscreen()
          : element.requestFullscreen();
        change.catch(() => {
          element.dispatchEvent(new CustomEvent("map-notice", {
            detail: "Fullscreen is unavailable in this browser window.",
          }));
        });
      },
    }];
  }
  return config;
}

function bindEvents(element, state, plotly) {
  if (state.bound) return;
  const selectArea = (event) => {
    const point = event?.points?.find((item) => state.selectable.has(item.customdata?.[0]));
    if (point) state.onSelect?.(point.customdata[0]);
  };
  element.on("plotly_click", selectArea);
  element.on("plotly_selected", selectArea);
  state.resizeObserver = new ResizeObserver(() => {
    const width = element.clientWidth;
    const height = mapHeight(element);
    if (width <= 0 || (width === state.width && height === state.height)) return;
    state.width = width;
    state.height = height;
    plotly.relayout(element, { height, autosize: true });
  });
  state.resizeObserver.observe(element);
  state.bound = true;
}

export async function renderMap(element, bundle, scored, shortlist, selectedId, layers, onSelect) {
  const plotly = window.Plotly;
  if (!plotly?.react) throw new Error("The interactive map library could not be loaded.");
  if (!bundle?.map?.data || !bundle.map.layout) throw new Error("This district has no usable map data.");

  let state = mapStates.get(element);
  if (!state) {
    state = { pending: Promise.resolve(), version: 0, bound: false, selectable: new Set() };
    mapStates.set(element, state);
  }
  const version = ++state.version;
  const operation = state.pending.catch(() => {}).then(async () => {
    if (version !== state.version) return;
    state.onSelect = onSelect;
    state.selectable = new Set(shortlist.map((row) => String(row.candidate_id)));

    const data = bundle.map.data
      .filter((trace) => !layerForTrace[trace.name] || layers.has(layerForTrace[trace.name]))
      .map((trace) => ({ ...trace }));

    if (layers.has("Area scores")) {
      data.push(candidateTrace(scored, {
        uid: "coffeespot-scores",
        mode: "markers",
        name: "Suitability grid",
        showlegend: false,
        marker: {
          size: 6,
          opacity: 0.52,
          color: scored.map((row) => Number(row.final_location_score)),
          colorscale: greenScale,
          cmin: 0,
          cmax: 100,
          showscale: true,
          colorbar: {
            title: { text: "Area score / 100", side: "top", font: { size: 12 } },
            orientation: "h",
            thickness: 7,
            lenmode: "pixels",
            len: 138,
            x: 0.98,
            xanchor: "right",
            y: 0.98,
            yanchor: "top",
            tickvals: [0, 50, 100],
            tickfont: { size: 12 },
            ticklabeloverflow: "allow",
            outlinewidth: 0,
            bgcolor: "rgba(255,255,255,0.92)",
            xpad: 8,
            ypad: 8,
          },
        },
        hoverinfo: "skip",
      }));
    }

    const selected = shortlist.find((row) => String(row.candidate_id) === String(selectedId));
    if (selected) {
      data.push(candidateTrace([selected], {
        uid: "coffeespot-selected",
        mode: "markers",
        name: "Selected search area",
        showlegend: false,
        hoverinfo: "skip",
        marker: {
          color: "rgba(217,133,82,0.15)",
          size: 46,
          line: { color: "#d98552", width: 2.5 },
        },
      }));
    }

    if (shortlist.length) {
      data.push(candidateTrace(shortlist, {
        uid: "coffeespot-shortlist",
        mode: "markers+text",
        name: "Shortlisted areas",
        marker: { color: "#173c2c", size: 30, line: { color: "#ffffff", width: 2.5 } },
        text: shortlist.map((row) => String(row.rank)),
        textposition: "middle center",
        textfont: { color: "#ffffff", size: 14, family: "Arial" },
        selected: { marker: { opacity: 1 } },
        unselected: { marker: { opacity: 1 } },
        hovertemplate: "<b>Area %{text}</b><br>Area score %{customdata[1]:.1f} / 100<extra></extra>",
      }));
    }

    const layout = {
      ...bundle.map.layout,
      autosize: true,
      height: mapHeight(element),
      uirevision: bundle.district ?? bundle.map.layout.uirevision,
      dragmode: "pan",
      clickmode: "event+select",
    };
    delete layout.width;
    state.width = element.clientWidth;
    state.height = layout.height;
    await plotly.react(element, data, layout, plotConfig(element, plotly));
    bindEvents(element, state, plotly);
  });
  state.pending = operation;
  return operation;
}
