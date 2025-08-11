<script lang="ts">
  import { onMount } from "svelte";
  import Chart from "chart.js/auto";
  const API_BASE = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";



  let filtros = { unidad: "", sexo: "", min_edad: "", max_edad: "" };
  let indicador = "Unidad";
  let indicadorFecha = "Fecha de llegada a la unidad";

  // Estado de tabla / búsqueda
  let items: any[] = [];
  let total = 0;
  let q = "";
  let limit = 400;
  let offset = 0;

  // Estado Modal CRUD
  let showModal = false;
  let editing: any = null; // null => crear; objeto => editar
  let form: Record<string, any> = {};

  // Refs para gráficas
  let lineCanvas: HTMLCanvasElement;
  let barCanvas: HTMLCanvasElement;
  let donutCanvas: HTMLCanvasElement;
  let lineChart: Chart | null = null;
  let barChart: Chart | null = null;
  let donutChart: Chart | null = null;

  let opciones = { unidad: [] as string[], sexo: [] as string[], categoricos: [] as string[], fechas: [] as string[] };

  function buildQuery(base: string) {
    const url = new URL(base);
    if (q) url.searchParams.set("q", q);
    if (filtros.unidad) url.searchParams.set("unidad", filtros.unidad);
    if (filtros.sexo) url.searchParams.set("sexo", filtros.sexo);
    if (filtros.min_edad) url.searchParams.set("min_edad", filtros.min_edad);
    if (filtros.max_edad) url.searchParams.set("max_edad", filtros.max_edad);
    return url;
  }

  async function loadTable() {
  const url = buildQuery(`${API_BASE}/api/records`);
  url.searchParams.set("limit", String(limit));
  url.searchParams.set("offset", String(offset));
  const r = await fetch(url);
  const data = await r.json();
  items = data.items ?? [];
  total = data.total ?? 0;
}

function applyFilters() {
  offset = 0;            // resetea paginación
  loadTable();
  loadMetrics();
}

  async function loadMetrics() {
  try {
    // construye URL con filtros + indicadores
    const url = buildQuery(`${API_BASE}/api/metrics`);
    url.searchParams.set("indicador", indicador);
    url.searchParams.set("indicador_fecha", indicadorFecha);

    const r = await fetch(url);
    if (!r.ok) throw new Error("Error al cargar métricas");
    const m = await r.json();

    // opciones para selects de filtros/indicadores
    if (m.opciones) {
      opciones = m.opciones;
      // si el indicador que tienes no existe (primer render), selecciona el primero disponible
      if (!opciones.categoricos.includes(indicador) && opciones.categoricos.length) {
        indicador = opciones.categoricos[0];
      }
      if (!opciones.fechas.includes(indicadorFecha) && opciones.fechas.length) {
        indicadorFecha = opciones.fechas[0];
      }
    }

    // BARRAS — distribución por indicador categórico elegido
    const dist = (m.distribucion ?? []);
    const labelsBar = dist.map((d: any) => d.label);
    const valuesBar = dist.map((d: any) => d.value);

    // LÍNEA — serie mensual por indicador de fecha elegido
    const serie = (m.serie_mensual ?? []);
    const labelsLinea = serie.map((d: any) => d.label);
    const valuesLinea = serie.map((d: any) => d.value);

    // DONA — distribución por sexo (fija; puedes cambiar a otro distribuidor)
    const distSexo = (m.dist_sexo ?? []);
    const labelsDonut = distSexo.map((d: any) => d.label);
    const valuesDonut = distSexo.map((d: any) => d.value);

    // Destruye instancias anteriores
    lineChart?.destroy();
    barChart?.destroy();
    donutChart?.destroy();

    // Línea (indicador de fecha)
    lineChart = new Chart(lineCanvas, {
      type: "line",
      data: {
        labels: labelsLinea,
        datasets: [
          {
            label: `Serie mensual: ${indicadorFecha}`,
            data: valuesLinea,
            tension: 0.35,
            pointRadius: 3,
            borderWidth: 2,
            fill: false
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } }
      }
    });

    // Barras (indicador categórico)
    barChart = new Chart(barCanvas, {
      type: "bar",
      data: {
        labels: labelsBar,
        datasets: [{ label: `Distribución: ${indicador}`, data: valuesBar, borderWidth: 1 }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } }
      }
    });

    // Dona (Sexo)
    donutChart = new Chart(donutCanvas, {
      type: "doughnut",
      data: {
        labels: labelsDonut,
        datasets: [{ data: valuesDonut }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "60%",
        plugins: { legend: { position: "bottom" } }
      }
    });
  } catch (err) {
    console.error(err);
    alert("No se pudieron cargar las métricas.");
  }
}


  function openCreate() {
    editing = null;
    form = {};
    showModal = true;
  }

  function openEdit(row: any) {
    editing = row;
    form = { ...row };
    showModal = true;
  }

  async function saveForm() {
    try {
      if (editing) {
        const r = await fetch(`${API_BASE}/api/records/${editing._id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(form)
        });
        if (!r.ok) throw new Error("Error al editar");
      } else {
        const r = await fetch(`${API_BASE}/api/records`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(form)
        });
        if (!r.ok) throw new Error("Error al crear");
      }
      showModal = false;
      await loadTable();
      await loadMetrics();
    } catch (err) {
      console.error(err);
      alert("No se pudo guardar el registro.");
    }
  }

  async function removeRow(row: any) {
    if (!confirm("¿Eliminar registro?")) return;
    try {
      const r = await fetch(`${API_BASE}/api/records/${row._id}`, { method: "DELETE" });
      if (!r.ok) throw new Error("Error al eliminar");
      await loadTable();
      await loadMetrics();
    } catch (err) {
      console.error(err);
      alert("No se pudo eliminar el registro.");
    }
  }

  function buscarEnter(e: KeyboardEvent) {
    if (e.key === "Enter") loadTable();
  }

  onMount(async () => {
    await loadTable();
    await loadMetrics();
  });
</script>

<style>
  :global(body) { background: #f7f7f8; color: #0f172a; }
  .container { max-width: 1100px; margin: 1.5rem auto; padding: 0 1rem; }
  .card { border-radius: 1rem; box-shadow: 0 4px 14px rgba(0,0,0,.08); background: #fff; }
  .chart { position: relative; height: 280px; }
  .grid { display: grid; gap: 1rem; }
  .grid-2 { grid-template-columns: 1fr; }
  @media (min-width: 1024px) { .grid-2 { grid-template-columns: 1fr 1fr; } }
  .toolbar input { padding: .5rem .7rem; border: 1px solid #ddd; border-radius: .6rem; width: 260px; }
  .btn { padding: .55rem .9rem; border-radius: .6rem; background: #111; color: #fff; cursor: pointer; }
  .btn.secondary { background: #2563eb; }
  .btn.plain { background: transparent; color: #111; border: 1px solid #ddd; }
  .modal { position: fixed; inset: 0; background: rgba(0,0,0,.4); display: flex; align-items: center; justify-content: center; }

  .table-container {
  max-height: 480px; /* alto máximo de la tabla */
  overflow-y: auto;
  overflow-x: auto;
  border: 1px solid #d1d5db;
  border-radius: 0.5rem;
}

.table {
  width: 100%;
  min-width: 800px; /* para que no se colapse en pantallas chicas */
  border-collapse: collapse;
}

.table thead {
  position: sticky;
  top: 0;
  background-color: #f3f4f6;
  z-index: 1;
}

.table th, .table td {
  padding: 0.5rem 0.75rem;
  border-bottom: 1px solid #e5e7eb;
}

.table-container::-webkit-scrollbar {
  height: 8px;
  width: 8px;
}

.table-container::-webkit-scrollbar-thumb {
  background: #9ca3af;
  border-radius: 4px;
}

</style>

<div class="container">
  <h1 style="font-weight:700; font-size:1.6rem; margin-bottom:.5rem;">Jovenes Valle de las Flores</h1>


  <!-- Barra de filtros responsive -->
<div class="card p-4 mb-4">
  <div class="flex flex-col gap-3 md:flex-row md:flex-wrap md:items-end">

    <!-- Unidad -->
    <div class="w-full md:w-1/3 lg:w-1/4 xl:w-2/12">
      <label class="block text-sm mb-1">Unidad</label>
      <select
        class="w-full border border-gray-300 rounded px-2 py-1"
        bind:value={filtros.unidad}
        on:change={applyFilters}
      >
        <option value="">(todas)</option>
        {#each opciones.unidad as u}
          <option value={u}>{u}</option>
        {/each}
      </select>
    </div>

    <!-- Sexo -->
    <div class="w-full md:w-1/3 lg:w-1/4 xl:w-2/12">
      <label class="block text-sm mb-1">Sexo</label>
      <select
        class="w-full border border-gray-300 rounded px-2 py-1"
        bind:value={filtros.sexo}
        on:change={applyFilters}
      >
        <option value="">(todos)</option>
        {#each opciones.sexo as s}
          <option value={s}>{s}</option>
        {/each}
      </select>
    </div>

    <!-- Rango de edad -->
    <div class="w-full md:flex-1">
      <label class="block text-sm mb-1">Rango de edad</label>
      <div class="flex items-center gap-3 flex-wrap">
        <label class="flex items-center gap-2">
          <span class="text-sm">Min</span>
          <input
            type="number"
            class="w-20 border border-gray-300 rounded px-2 py-1"
            bind:value={filtros.min_edad}
            on:input={applyFilters}
          />
        </label>

        <label class="flex items-center gap-2">
          <span class="text-sm">Max</span>
          <input
            type="number"
            class="w-20 border border-gray-300 rounded px-2 py-1"
            bind:value={filtros.max_edad}
            on:input={applyFilters}
          />
        </label>
      </div>
    </div>

    <!-- (Opcional) Botón de limpiar -->
    <div class="w-full md:w-auto md:ml-auto">
      <button
        class="w-full md:w-auto border border-gray-300 rounded px-3 py-2"
        on:click={() => { filtros = { unidad:'', sexo:'', min_edad:'', max_edad:'' }; applyFilters(); }}
      >
        Limpiar filtros
      </button>
    </div>

  </div>
</div>


<!-- Selectores de indicador -->
<div class="card" style="padding:1rem; margin-bottom:1rem;">
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:.7rem;">
    <div>
      <div>Indicador categórico (barras)</div>
      <select bind:value={indicador} on:change={() => loadMetrics()}>
        {#each opciones.categoricos as c}<option value={c}>{c}</option>{/each}
      </select>
    </div>
    <!-- <div>
      <div>Indicador de fecha (línea mensual)</div>
      <select bind:value={indicadorFecha} on:change={() => loadMetrics()}>
        {#each opciones.fechas as f}<option value={f}>{f}</option>{/each}
      </select>
    </div> -->
  </div>
</div>

  <!-- Controles -->
  <div class="toolbar" style="display:flex; gap:.5rem; align-items:center; margin:.6rem 0 1rem;">
    <input
      placeholder="Buscar..."
      bind:value={q}
      on:keydown={buscarEnter}
    />
    <button class="btn" on:click={loadTable}>Buscar</button>
    <div style="flex:1;"></div>
    <button class="btn secondary" on:click={openCreate}>Nuevo registro</button>
  </div>

  <!-- Gráficas -->
  <div class="grid grid-2" style="margin-bottom:1rem;">
        <!-- Línea -->
    <div class="card" style="padding:1rem;">
    <div style="font-weight:600; margin-bottom:.4rem;">
        Serie mensual — {indicadorFecha}
    </div>
    <div class="chart"><canvas bind:this={lineCanvas}></canvas></div>
    </div>

    <!-- Barras -->
    <div class="card" style="padding:1rem;">
    <div style="font-weight:600; margin-bottom:.4rem;">
        Distribución — {indicador}
    </div>
    <div class="chart"><canvas bind:this={barCanvas}></canvas></div>
    </div>

    <!-- Dona (sexo) -->
    <div class="card" style="padding:1rem; grid-column:1/-1;">
    <div style="font-weight:600; margin-bottom:.4rem;">
        Distribución por sexo
    </div>
    <div class="chart" style="max-width:600px; margin:auto;"><canvas bind:this={donutCanvas}></canvas></div>
    </div>
  </div>

  <!-- Tabla -->
  <div class="table-container w-full">
    <!-- Encabezado de sección -->
    <div class="flex justify-between items-center mb-2">
      <div class="font-semibold">Registros (total {total})</div>
    </div>

    <!-- Contenedor con scroll -->
    <div class="overflow-x-auto border border-gray-300 rounded-lg">
      <div class="max-h-[480px] overflow-y-auto">
        <table class="min-w-[800px] w-full text-sm border-collapse">
          <thead class="bg-gray-100 sticky top-0 z-10">
            <tr>
              <th class="px-3 py-2 text-left font-semibold border-b">Nombre de preferencia&nbsp;</th>
              <th class="px-3 py-2 text-left font-semibold border-b">Unidad</th>
              <th class="px-3 py-2 text-left font-semibold border-b">Edad</th>
              <th class="px-3 py-2 text-left font-semibold border-b">Sexo</th>
              <th class="px-3 py-2 text-left font-semibold border-b">Estado de seminario</th>
              <th class="px-3 py-2 text-left font-semibold border-b w-40">Acciones</th>
            </tr>
          </thead>

          <tbody class="divide-y">
            {#each items as row}
              <tr>
                <td class="px-3 py-2 whitespace-nowrap">{row["Nombre de preferencia\xa0"]}</td>
                <td class="px-3 py-2 whitespace-nowrap">{row.Unidad}</td>
                <td class="px-3 py-2 whitespace-nowrap">{row.Edad}</td>
                <td class="px-3 py-2 whitespace-nowrap">{row["Sexo"]}</td>
                <td class="px-3 py-2">{row["Estado de seminario"]}</td>
                <td class="px-3 py-2">
                  <button class="btn plain mr-2" on:click={() => openEdit(row)}>Editar</button>
                  <button class="btn plain" on:click={() => removeRow(row)}>Eliminar</button>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </div>
  </div>
</div> <!-- 👈 cierra SOLAMENTE el .container -->

<!-- Modal CRUD -->
{#if showModal}
  <div class="modal">
    <div class="card" style="width:min(720px, 94vw); padding:1rem;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:.7rem;">
        <strong>{editing ? "Editar" : "Nuevo"} registro</strong>
        <button class="btn plain" on:click={() => showModal=false}>✕</button>
      </div>

      <div style="display:grid; grid-template-columns:1fr 1fr; gap:.7rem;">
        <div>
          <div>Nombre de preferencia</div>
          <input bind:value={form["Nombre de preferencia\xa0"]} style="width:100%; padding:.45rem; border:1px solid #ddd; border-radius:.5rem;" />
        </div>
        <div>
          <div>Unidad</div>
          <input bind:value={form["Unidad"]} style="width:100%; padding:.45rem; border:1px solid #ddd; border-radius:.5rem;" />
        </div>
        <div>
          <div>Edad</div>
          <input type="number" bind:value={form["Edad"]} style="width:100%; padding:.45rem; border:1px solid #ddd; border-radius:.5rem;" />
        </div>
        <div>
          <div>Sexo</div>
          <input bind:value={form["Sexo"]} style="width:100%; padding:.45rem; border:1px solid #ddd; border-radius:.5rem;" />
        </div>
        <div style="grid-column: 1 / -1;">
          <div>Estado de seminario</div>
          <input bind:value={form["Estado de seminario"]} style="width:100%; padding:.45rem; border:1px solid #ddd; border-radius:.5rem;" />
        </div>
      </div>

      <div style="display:flex; justify-content:flex-end; gap:.5rem; margin-top:1rem;">
        <button class="btn plain" on:click={() => showModal=false}>Cancelar</button>
        <button class="btn" on:click={saveForm}>Guardar</button>
      </div>
    </div>
  </div>
{/if}
