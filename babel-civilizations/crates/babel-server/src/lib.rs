use std::collections::HashMap;
use std::net::{IpAddr, SocketAddr};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, Method, StatusCode};
use axum::middleware::{self, Next};
use axum::response::{Html, IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use axum::extract::Request;
use babel_core::config::{ExperimentConfig, ServerSection};
use babel_core::error::{Error, Result};
use babel_experiments::{default_config, EvalMode, Trainer};
use babel_storage::{ExperimentRecord, Store};
use futures_util::{SinkExt, StreamExt};
use serde::Deserialize;
use serde_json::{json, Value};

#[derive(Clone)]
pub struct AppState {
    inner: Arc<Mutex<Inner>>,
}

struct Live {
    trainer: Trainer,
    record: ExperimentRecord,
    paused: bool,
    mode: String,
}

struct Inner {
    store: Store,
    token: String,
    server: ServerSection,
    live: HashMap<String, Live>,
    started: std::time::Instant,
}

impl AppState {
    pub fn open(data_dir: &std::path::Path, server: ServerSection) -> Result<Self> {
        let store = Store::open(data_dir)?;
        let token = store.ensure_token()?;
        Ok(Self {
            inner: Arc::new(Mutex::new(Inner {
                store,
                token,
                server,
                live: HashMap::new(),
                started: std::time::Instant::now(),
            })),
        })
    }

    pub fn token(&self) -> String {
        self.inner.lock().unwrap().token.clone()
    }

    pub fn recover(&self) -> Result<()> {
        let mut inner = self.inner.lock().unwrap();
        let records = inner.store.list()?;
        for record in records {
            if record.status == "running" {
                if let Ok(Some(path)) = inner.store.latest_checkpoint(&record.id) {
                    if let Ok(trainer) = inner.store.load_checkpoint::<Trainer>(&path) {
                        inner.live.insert(
                            record.id.clone(),
                            Live {
                                trainer,
                                record,
                                paused: false,
                                mode: "max".into(),
                            },
                        );
                    }
                }
            }
        }
        Ok(())
    }
}

pub fn router(state: AppState) -> Router {
    Router::new()
        .route("/", get(index))
        .route("/app.js", get(app_js))
        .route("/app.css", get(app_css))
        .route("/api/health", get(health))
        .route("/api/overview", get(overview))
        .route("/api/experiments", get(list_experiments).post(create_experiment))
        .route("/api/experiments/:id", get(get_experiment))
        .route("/api/experiments/:id/pause", post(pause_experiment))
        .route("/api/experiments/:id/resume", post(resume_experiment))
        .route("/api/experiments/:id/stop", post(stop_experiment))
        .route("/api/experiments/:id/step", post(step_experiment))
        .route("/api/experiments/:id/checkpoint", post(checkpoint_experiment))
        .route("/api/experiments/:id/fork", post(fork_experiment))
        .route("/api/experiments/:id/metrics", get(metrics))
        .route("/api/experiments/:id/messages", get(messages))
        .route("/api/experiments/:id/vocabulary", get(vocabulary))
        .route("/api/experiments/:id/agents", get(agents))
        .route("/api/experiments/:id/world", get(world))
        .route("/api/experiments/:id/semantics", get(semantics))
        .route("/api/experiments/:id/grammar", get(grammar))
        .route("/api/experiments/:id/evolution", get(evolution))
        .route("/api/experiments/:id/report", get(report))
        .route("/api/experiments/:id/export", get(export_experiment))
        .route("/api/experiments/:id/controls", post(controls))
        .route("/api/experiments/:id/intervene", post(intervene))
        .route("/api/experiments/:id/weights", get(weights))
        .route("/api/import", post(import_experiment))
        .route("/api/compare", get(compare))
        .route("/api/civilizations", get(civilizations))
        .route("/api/resources", get(resources))
        .route("/api/settings", get(settings))
        .route("/api/benchmark", get(benchmark_route))
        .route("/api/ws", get(ws_handler))
        .layer(middleware::from_fn_with_state(state.clone(), access_guard))
        .with_state(state)
}

async fn access_guard(
    State(state): State<AppState>,
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    request: Request,
    next: Next,
) -> Response {
    if !lan_allowed(&state, Some(addr)) {
        return (StatusCode::FORBIDDEN, "доступ разрешён только из локальной сети").into_response();
    }
    let path = request.uri().path().to_string();
    let observer = {
        let inner = state.inner.lock().unwrap();
        inner.server.observer_mode
    };
    let observation = request.method() == Method::GET
        && path.starts_with("/api/")
        && path != "/api/health";
    if observation && !observer && !authorized(&state, request.headers()) && !query_token_ok(&state, request.uri().query()) {
        return (StatusCode::UNAUTHORIZED, "режим наблюдателя выключен, нужен токен").into_response();
    }
    next.run(request).await
}

fn query_token_ok(state: &AppState, query: Option<&str>) -> bool {
    let Some(query) = query else { return false };
    let token = state.inner.lock().unwrap().token.clone();
    query.split('&').any(|part| part.strip_prefix("token=") == Some(token.as_str()))
}

pub async fn serve(state: AppState, host: &str, port: u16) -> Result<()> {
    let addr: SocketAddr = format!("{host}:{port}")
        .parse()
        .map_err(|e| Error::msg(format!("bad address: {e}")))?;
    let listener = tokio::net::TcpListener::bind(addr).await?;
    let ticker = state.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(Duration::from_millis(250)).await;
            tick(&ticker);
        }
    });
    axum::serve(
        listener,
        router(state).into_make_service_with_connect_info::<SocketAddr>(),
    )
    .await
    .map_err(|e| Error::msg(e.to_string()))?;
    Ok(())
}

fn tick(state: &AppState) {
    let mut inner = state.inner.lock().unwrap();
    let ids: Vec<String> = inner.live.keys().cloned().collect();
    for id in ids {
        let Some(live) = inner.live.get_mut(&id) else { continue };
        if live.paused || live.trainer.status == "stopped" || live.trainer.status == "completed" {
            continue;
        }
        let steps = match live.mode.as_str() {
            "step" => 0,
            "background" => 8,
            _ => 64,
        };
        if steps > 0 {
            live.trainer.train_steps(steps);
        }
        if live.trainer.step % 4000 < steps {
            let step = live.trainer.step;
            let acc = live.trainer.accuracy_ema;
            let keep = live.trainer.config.runtime.checkpoint_keep;
            let snapshot = live.trainer.clone();
            let _ = inner.store.add_metric(&id, step, "accuracy_ema", acc);
            let _ = inner.store.save_checkpoint(&id, step, &snapshot, keep);
        }
    }
}

fn authorized(state: &AppState, headers: &HeaderMap) -> bool {
    let inner = state.inner.lock().unwrap();
    if !inner.server.auth_enabled {
        return true;
    }
    let expected = inner.token.clone();
    drop(inner);
    let bearer = headers
        .get("authorization")
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .unwrap_or("");
    let alt = headers
        .get("x-babel-token")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("");
    bearer == expected || alt == expected
}

fn lan_allowed(state: &AppState, addr: Option<SocketAddr>) -> bool {
    let inner = state.inner.lock().unwrap();
    if !inner.server.lan_only {
        return true;
    }
    let Some(addr) = addr else { return true };
    is_local(addr.ip())
}

fn is_local(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v) => {
            v.is_loopback() || v.is_private() || v.is_link_local() || v.octets()[0] == 127
        }
        IpAddr::V6(v) => v.is_loopback() || (v.segments()[0] & 0xfe00) == 0xfc00,
    }
}

async fn index() -> Html<&'static str> {
    Html(include_str!("../../../frontend/embed/index.html"))
}

async fn app_js() -> Response {
    (
        [(axum::http::header::CONTENT_TYPE, "application/javascript")],
        include_str!("../../../frontend/embed/app.js"),
    )
        .into_response()
}

async fn app_css() -> Response {
    (
        [(axum::http::header::CONTENT_TYPE, "text/css")],
        include_str!("../../../frontend/embed/app.css"),
    )
        .into_response()
}

async fn health() -> Json<Value> {
    Json(json!({"ok": true, "engine": babel_core::ENGINE_VERSION}))
}

async fn overview(State(state): State<AppState>) -> Json<Value> {
    let inner = state.inner.lock().unwrap();
    let experiments: Vec<Value> = inner
        .live
        .iter()
        .map(|(id, live)| {
            json!({
                "id": id,
                "name": live.record.name,
                "scenario": live.record.scenario,
                "status": if live.paused { "paused" } else { live.trainer.status.as_str() },
                "step": live.trainer.step,
                "accuracy": live.trainer.accuracy_ema,
                "intervened": live.trainer.intervened,
            })
        })
        .collect();
    Json(json!({
        "experiments": experiments,
        "uptime_seconds": inner.started.elapsed().as_secs(),
        "count": experiments.len(),
    }))
}

async fn list_experiments(State(state): State<AppState>) -> Response {
    let inner = state.inner.lock().unwrap();
    match inner.store.list() {
        Ok(list) => Json(list).into_response(),
        Err(err) => (StatusCode::INTERNAL_SERVER_ERROR, err.to_string()).into_response(),
    }
}

#[derive(Deserialize)]
struct CreateBody {
    scenario: Option<String>,
    name: Option<String>,
    seed: Option<u64>,
    config_toml: Option<String>,
}

async fn create_experiment(
    State(state): State<AppState>,
    headers: HeaderMap,
    Json(body): Json<CreateBody>,
) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut cfg = if let Some(text) = body.config_toml {
        match ExperimentConfig::from_toml(&text) {
            Ok(cfg) => cfg,
            Err(err) => return (StatusCode::BAD_REQUEST, err.to_string()).into_response(),
        }
    } else {
        default_config(body.scenario.as_deref().unwrap_or("emergent_naming"))
    };
    if let Some(name) = body.name {
        cfg.experiment.name = name;
    }
    if let Some(seed) = body.seed {
        cfg.experiment.seed = seed;
    }
    let id = babel_core::new_id();
    let record = ExperimentRecord {
        id: id.clone(),
        name: cfg.experiment.name.clone(),
        scenario: cfg.experiment.scenario.clone(),
        seed: cfg.experiment.seed,
        config_toml: cfg.to_toml().unwrap_or_default(),
        engine_version: babel_core::ENGINE_VERSION.into(),
        commit_hash: babel_core::commit_hash().into(),
        started_at: babel_core::now_rfc3339(),
        status: "running".into(),
        intervened: false,
        parent_id: None,
    };
    let mut inner = state.inner.lock().unwrap();
    if let Err(err) = inner.store.insert_experiment(&record) {
        return (StatusCode::INTERNAL_SERVER_ERROR, err.to_string()).into_response();
    }
    let mode = cfg.runtime.mode.clone();
    inner.live.insert(
        id.clone(),
        Live {
            trainer: Trainer::new(cfg),
            record,
            paused: false,
            mode,
        },
    );
    Json(json!({"id": id})).into_response()
}

fn snapshot_of(state: &AppState, id: &str) -> Option<babel_experiments::Snapshot> {
    let inner = state.inner.lock().unwrap();
    inner.live.get(id).map(|live| live.trainer.snapshot())
}

async fn get_experiment(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    if let Some(snap) = snapshot_of(&state, &id) {
        return Json(snap).into_response();
    }
    let inner = state.inner.lock().unwrap();
    match inner.store.get(&id) {
        Ok(record) => Json(record).into_response(),
        Err(_) => (StatusCode::NOT_FOUND, "эксперимент не найден").into_response(),
    }
}

async fn pause_experiment(State(state): State<AppState>, headers: HeaderMap, Path(id): Path<String>) -> Response {
    set_paused(&state, &headers, &id, true)
}

async fn resume_experiment(State(state): State<AppState>, headers: HeaderMap, Path(id): Path<String>) -> Response {
    set_paused(&state, &headers, &id, false)
}

fn set_paused(state: &AppState, headers: &HeaderMap, id: &str, paused: bool) -> Response {
    if !authorized(state, headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get_mut(id) {
        live.paused = paused;
        live.trainer.status = if paused { "paused".into() } else { "running".into() };
        let _ = inner.store.set_status(id, if paused { "paused" } else { "running" });
        return Json(json!({"ok": true, "paused": paused})).into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

async fn stop_experiment(State(state): State<AppState>, headers: HeaderMap, Path(id): Path<String>) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get_mut(&id) {
        live.trainer.status = "stopped".into();
        live.paused = true;
        let _ = inner.store.set_status(&id, "stopped");
        return Json(json!({"ok": true})).into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

async fn step_experiment(State(state): State<AppState>, headers: HeaderMap, Path(id): Path<String>) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get_mut(&id) {
        live.trainer.train_steps(1);
        return Json(live.trainer.snapshot()).into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

async fn checkpoint_experiment(State(state): State<AppState>, headers: HeaderMap, Path(id): Path<String>) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let inner = state.inner.lock().unwrap();
    let Some(live) = inner.live.get(&id) else {
        return (StatusCode::NOT_FOUND, "эксперимент не найден").into_response();
    };
    let trainer = live.trainer.clone();
    let step = trainer.step;
    let keep = trainer.config.runtime.checkpoint_keep;
    match inner.store.save_checkpoint(&id, step, &trainer, keep) {
        Ok(path) => Json(json!({"path": path})).into_response(),
        Err(err) => (StatusCode::INTERNAL_SERVER_ERROR, err.to_string()).into_response(),
    }
}

#[derive(Deserialize)]
struct ForkBody {
    name: Option<String>,
}

async fn fork_experiment(
    State(state): State<AppState>,
    headers: HeaderMap,
    Path(id): Path<String>,
    Json(body): Json<ForkBody>,
) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut inner = state.inner.lock().unwrap();
    let Some(live) = inner.live.get(&id) else {
        return (StatusCode::NOT_FOUND, "эксперимент не найден").into_response();
    };
    let mut trainer = live.trainer.clone();
    trainer.intervened = true;
    let new_id = babel_core::new_id();
    let mut record = live.record.clone();
    record.id = new_id.clone();
    record.name = body.name.unwrap_or_else(|| format!("{}-fork", record.name));
    record.parent_id = Some(id.clone());
    record.intervened = true;
    record.started_at = babel_core::now_rfc3339();
    let _ = inner.store.insert_experiment(&record);
    let _ = inner.store.add_intervention(&new_id, "fork", "создано ответвление");
    inner.live.insert(
        new_id.clone(),
        Live {
            trainer,
            record,
            paused: true,
            mode: "max".into(),
        },
    );
    Json(json!({"id": new_id})).into_response()
}

async fn metrics(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    let inner = state.inner.lock().unwrap();
    let history = inner
        .live
        .get(&id)
        .map(|live| live.trainer.history.clone())
        .unwrap_or_default();
    let stored = inner.store.metrics(&id).unwrap_or_default();
    Json(json!({"history": history, "stored": stored})).into_response()
}

async fn messages(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    Json(snapshot_of(&state, &id).map(|s| s.messages).unwrap_or_default()).into_response()
}

async fn vocabulary(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    Json(snapshot_of(&state, &id).map(|s| s.vocabulary).unwrap_or_default()).into_response()
}

async fn agents(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    Json(snapshot_of(&state, &id).map(|s| s.agents).unwrap_or_default()).into_response()
}

async fn world(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    Json(snapshot_of(&state, &id)).into_response()
}

async fn semantics(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    let snap = snapshot_of(&state, &id);
    Json(json!({
        "points": snap.as_ref().map(|s| s.semantics.clone()).unwrap_or_default(),
        "clusters": snap.map(|s| s.clusters).unwrap_or_default(),
    }))
    .into_response()
}

async fn grammar(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    Json(snapshot_of(&state, &id).map(|s| s.grammar).unwrap_or_default()).into_response()
}

async fn evolution(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    let snap = snapshot_of(&state, &id);
    Json(json!({
        "generation": snap.as_ref().map(|s| s.generation).unwrap_or(0),
        "notes": snap.as_ref().map(|s| s.notes.clone()).unwrap_or_default(),
        "history": state.inner.lock().unwrap().live.get(&id).map(|l| l.trainer.history.clone()).unwrap_or_default(),
    }))
    .into_response()
}

async fn report(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    let inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get(&id) {
        let snap = live.trainer.snapshot();
        let text = format!(
            "# Отчёт {}\n\nШаг: {}\nТочность: {:.3}\nСценарий: {}\n",
            id, snap.step, snap.accuracy, snap.scenario
        );
        return text.into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

async fn export_experiment(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    let inner = state.inner.lock().unwrap();
    let dest = inner.store.root.join(format!("{id}.tar.zst"));
    match inner.store.export_archive(&id, &dest) {
        Ok(()) => match std::fs::read(&dest) {
            Ok(bytes) => (
                [(axum::http::header::CONTENT_TYPE, "application/zstd")],
                bytes,
            )
                .into_response(),
            Err(err) => (StatusCode::INTERNAL_SERVER_ERROR, err.to_string()).into_response(),
        },
        Err(err) => (StatusCode::INTERNAL_SERVER_ERROR, err.to_string()).into_response(),
    }
}

async fn controls(State(state): State<AppState>, headers: HeaderMap, Path(id): Path<String>) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get_mut(&id) {
        let report = live.trainer.run_controls();
        return Json(report).into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

#[derive(Deserialize)]
struct InterveneBody {
    kind: String,
    detail: Option<String>,
}

async fn intervene(
    State(state): State<AppState>,
    headers: HeaderMap,
    Path(id): Path<String>,
    Json(body): Json<InterveneBody>,
) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let mut inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get_mut(&id) {
        let detail = body.detail.unwrap_or_default();
        live.trainer.intervene(&body.kind, &detail);
        let snap = live.trainer.snapshot();
        let _ = inner.store.add_intervention(&id, &body.kind, &detail);
        return Json(snap).into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

async fn weights(State(state): State<AppState>, Path(id): Path<String>) -> Response {
    let inner = state.inner.lock().unwrap();
    if let Some(live) = inner.live.get(&id) {
        return Json(live.trainer.export_weights()).into_response();
    }
    (StatusCode::NOT_FOUND, "эксперимент не найден").into_response()
}

async fn import_experiment(State(state): State<AppState>, headers: HeaderMap, body: axum::body::Bytes) -> Response {
    if !authorized(&state, &headers) {
        return (StatusCode::UNAUTHORIZED, "нужен токен администратора").into_response();
    }
    let inner = state.inner.lock().unwrap();
    let path = inner.store.root.join("import.tar.zst");
    if let Err(err) = std::fs::write(&path, &body) {
        return (StatusCode::INTERNAL_SERVER_ERROR, err.to_string()).into_response();
    }
    match inner.store.import_archive(&path) {
        Ok(id) => Json(json!({"id": id})).into_response(),
        Err(err) => (StatusCode::BAD_REQUEST, err.to_string()).into_response(),
    }
}

#[derive(Deserialize)]
struct CompareQuery {
    a: String,
    b: String,
}

async fn compare(State(state): State<AppState>, Query(query): Query<CompareQuery>) -> Response {
    let inner = state.inner.lock().unwrap();
    let Some(mut left) = inner.live.get(&query.a).map(|l| l.trainer.clone()) else {
        return (StatusCode::NOT_FOUND, "первый эксперимент не найден").into_response();
    };
    let Some(mut right) = inner.live.get(&query.b).map(|l| l.trainer.clone()) else {
        return (StatusCode::NOT_FOUND, "второй эксперимент не найден").into_response();
    };
    let result = left.compare_latents(&mut right);
    Json(result).into_response()
}

async fn civilizations(State(state): State<AppState>) -> Response {
    let inner = state.inner.lock().unwrap();
    let items: Vec<Value> = inner
        .live
        .iter()
        .map(|(id, live)| {
            json!({
                "id": id,
                "seed": live.record.seed,
                "scenario": live.record.scenario,
                "accuracy": live.trainer.accuracy_ema,
                "vocabulary": live.trainer.snapshot().vocabulary,
            })
        })
        .collect();
    Json(items).into_response()
}

async fn resources(State(state): State<AppState>) -> Json<Value> {
    let inner = state.inner.lock().unwrap();
    let disk = inner.store.disk_usage();
    let rss = memory_rss();
    Json(json!({
        "disk_bytes": disk,
        "rss_bytes": rss,
        "threads": std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1),
        "uptime_seconds": inner.started.elapsed().as_secs(),
        "live_experiments": inner.live.len(),
    }))
}

fn memory_rss() -> u64 {
    std::fs::read_to_string("/proc/self/statm")
        .ok()
        .and_then(|s| s.split_whitespace().nth(1)?.parse::<u64>().ok())
        .map(|pages| pages * 4096)
        .unwrap_or(0)
}

async fn settings(State(state): State<AppState>) -> Json<Value> {
    let inner = state.inner.lock().unwrap();
    Json(json!({
        "host": inner.server.host,
        "port": inner.server.port,
        "lan_only": inner.server.lan_only,
        "auth_enabled": inner.server.auth_enabled,
        "observer_mode": inner.server.observer_mode,
    }))
}

async fn benchmark_route() -> Json<Value> {
    Json(run_benchmark())
}

pub fn run_benchmark() -> Value {
    let mut cfg = default_config("emergent_naming");
    cfg.training.batch_size = 32;
    let mut trainer = Trainer::new(cfg);
    let start = std::time::Instant::now();
    trainer.train_steps(512);
    let train_s = start.elapsed().as_secs_f64();
    let infer_start = std::time::Instant::now();
    let _ = trainer.evaluate(64, EvalMode::Normal);
    let infer_s = infer_start.elapsed().as_secs_f64();
    let bytes = bincode::serialize(&trainer).map(|b| b.len()).unwrap_or(0);
    json!({
        "environment_steps_per_second": 512.0 / train_s.max(1e-6),
        "agent_steps_per_second": 1024.0 / train_s.max(1e-6),
        "training_samples_per_second": 512.0 / train_s.max(1e-6),
        "inference_latency_ms": infer_s * 1000.0 / 64.0,
        "training_latency_ms": train_s * 1000.0 / 512.0,
        "memory_bytes": memory_rss(),
        "checkpoint_size_bytes": bytes,
        "measured": true,
    })
}

async fn ws_handler(ws: WebSocketUpgrade, State(state): State<AppState>) -> Response {
    ws.on_upgrade(move |socket| socket_loop(socket, state))
}

async fn socket_loop(socket: WebSocket, state: AppState) {
    let (mut sender, mut receiver) = socket.split();
    let mut interval = tokio::time::interval(Duration::from_millis(500));
    loop {
        tokio::select! {
            _ = interval.tick() => {
                let payload = {
                    let inner = state.inner.lock().unwrap();
                    let items: Vec<Value> = inner.live.iter().map(|(id, live)| {
                        json!({"id": id, "snapshot": live.trainer.snapshot()})
                    }).collect();
                    json!({"experiments": items}).to_string()
                };
                if sender.send(Message::Text(payload)).await.is_err() {
                    break;
                }
            }
            incoming = receiver.next() => {
                match incoming {
                    Some(Ok(Message::Close(_))) | None => break,
                    Some(Err(_)) => break,
                    _ => {}
                }
            }
        }
    }
}

pub fn lan_addresses() -> Vec<String> {
    let mut out = Vec::new();
    if let Ok(ifaces) = if_addrs::get_if_addrs() {
        for iface in ifaces {
            if iface.is_loopback() {
                continue;
            }
            if let IpAddr::V4(ip) = iface.ip() {
                if ip.is_private() || ip.is_link_local() {
                    out.push(ip.to_string());
                }
            }
        }
    }
    out
}

pub fn client_allowed(lan_only: bool, ip: IpAddr) -> bool {
    !lan_only || is_local(ip)
}

