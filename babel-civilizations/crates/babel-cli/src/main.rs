use std::path::PathBuf;

use babel_core::config::{ExperimentConfig, ServerSection};
use babel_experiments::{default_config, EvalMode, Trainer};
use babel_server::{lan_addresses, run_benchmark, serve, AppState};
use babel_storage::{ExperimentRecord, Store};
use clap::{Parser, Subcommand};

#[derive(Parser)]
#[command(name = "babel", about = "Babel research platform")]
struct Cli {
    #[arg(long, global = true, default_value = "data")]
    data_dir: PathBuf,
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    Serve {
        #[arg(long, default_value = "0.0.0.0")]
        host: String,
        #[arg(long, default_value_t = 8787)]
        port: u16,
    },
    Benchmark,
    Run {
        config: PathBuf,
        #[arg(long)]
        seed: Option<u64>,
        #[arg(long)]
        steps: Option<u64>,
    },
    List,
    Pause { id: String },
    Resume { id: String },
    Stop { id: String },
    Checkpoint { id: String },
    Fork {
        id: String,
        #[arg(long)]
        name: String,
    },
    Export {
        id: String,
        #[arg(long)]
        out: Option<PathBuf>,
    },
    Import { archive: PathBuf },
    Analyze { id: String },
    Compare { id1: String, id2: String },
}

fn main() {
    let cli = Cli::parse();
    if let Err(err) = run(cli) {
        eprintln!("{err}");
        std::process::exit(1);
    }
}

fn run(cli: Cli) -> Result<(), Box<dyn std::error::Error>> {
    match cli.command {
        Command::Serve { host, port } => {
            let mut server = ServerSection::default();
            server.host = host.clone();
            server.port = port;
            let state = AppState::open(&cli.data_dir, server)?;
            state.recover()?;
            println!("Babel is running\n");
            println!("Local:\nhttp://localhost:{port}\n");
            println!("LAN:");
            for ip in lan_addresses() {
                println!("http://{ip}:{port}");
            }
            println!("\nAdmin token: {}", state.token());
            let rt = tokio::runtime::Runtime::new()?;
            rt.block_on(serve(state, &host, port))?;
        }
        Command::Benchmark => {
            let report = run_benchmark();
            println!("{}", serde_json::to_string_pretty(&report)?);
            let path = cli.data_dir.join("benchmark.json");
            std::fs::create_dir_all(&cli.data_dir)?;
            std::fs::write(path, serde_json::to_string_pretty(&report)?)?;
        }
        Command::Run { config, seed, steps } => {
            let mut cfg = if config.exists() {
                ExperimentConfig::load(&config)?
            } else {
                default_config("emergent_naming")
            };
            if let Some(seed) = seed {
                cfg.experiment.seed = seed;
            }
            let steps = steps.unwrap_or(cfg.experiment.max_agent_steps.min(120_000));
            let store = Store::open(&cli.data_dir)?;
            let id = babel_core::new_id();
            let record = ExperimentRecord {
                id: id.clone(),
                name: cfg.experiment.name.clone(),
                scenario: cfg.experiment.scenario.clone(),
                seed: cfg.experiment.seed,
                config_toml: cfg.to_toml()?,
                engine_version: babel_core::ENGINE_VERSION.into(),
                commit_hash: babel_core::commit_hash().into(),
                started_at: babel_core::now_rfc3339(),
                status: "running".into(),
                intervened: false,
                parent_id: None,
            };
            store.insert_experiment(&record)?;
            let mut trainer = Trainer::new(cfg);
            let chunk = 4000u64;
            let mut done = 0u64;
            while done < steps {
                let n = chunk.min(steps - done);
                trainer.train_steps(n);
                done += n;
                let acc = trainer.evaluate(128, EvalMode::Normal);
                store.add_metric(&id, trainer.step, "accuracy", acc)?;
                println!("id={id} step={} accuracy={acc:.3}", trainer.step);
                store.save_checkpoint(&id, trainer.step, &trainer, trainer.config.runtime.checkpoint_keep)?;
            }
            let report = trainer.run_controls();
            let text = format!(
                "# Report {id}\n\naccuracy: {:.3}\nchance: {:.3}\ncontrols: {}\n",
                report.accuracy,
                report.chance,
                serde_json::to_string_pretty(&report)?
            );
            store.write_report(&id, &text)?;
            store.set_status(&id, "completed")?;
            println!("{text}");
            println!("experiment {id}");
        }
        Command::List => {
            let store = Store::open(&cli.data_dir)?;
            for item in store.list()? {
                println!("{} {} {} {}", item.id, item.name, item.scenario, item.status);
            }
        }
        Command::Pause { id } => set_status(&cli.data_dir, &id, "paused")?,
        Command::Resume { id } => set_status(&cli.data_dir, &id, "running")?,
        Command::Stop { id } => set_status(&cli.data_dir, &id, "stopped")?,
        Command::Checkpoint { id } => {
            let store = Store::open(&cli.data_dir)?;
            if let Some(path) = store.latest_checkpoint(&id)? {
                let trainer: Trainer = store.load_checkpoint(&path)?;
                let saved = store.save_checkpoint(&id, trainer.step, &trainer, 5)?;
                println!("{}", saved.display());
            } else {
                println!("no checkpoint for {id}");
            }
        }
        Command::Fork { id, name } => {
            let store = Store::open(&cli.data_dir)?;
            let source = store.get(&id)?;
            let mut record = source.clone();
            record.id = babel_core::new_id();
            record.name = name;
            record.parent_id = Some(id.clone());
            record.intervened = true;
            record.status = "paused".into();
            store.insert_experiment(&record)?;
            if let Some(path) = store.latest_checkpoint(&id)? {
                let trainer: Trainer = store.load_checkpoint(&path)?;
                store.save_checkpoint(&record.id, trainer.step, &trainer, 5)?;
            }
            store.add_intervention(&record.id, "fork", "forked from parent")?;
            println!("{}", record.id);
        }
        Command::Export { id, out } => {
            let store = Store::open(&cli.data_dir)?;
            let dest = out.unwrap_or_else(|| PathBuf::from(format!("{id}.tar.zst")));
            store.export_archive(&id, &dest)?;
            println!("{}", dest.display());
        }
        Command::Import { archive } => {
            let store = Store::open(&cli.data_dir)?;
            let id = store.import_archive(&archive)?;
            println!("{id}");
        }
        Command::Analyze { id } => {
            let store = Store::open(&cli.data_dir)?;
            if let Some(path) = store.latest_checkpoint(&id)? {
                let trainer: Trainer = store.load_checkpoint(&path)?;
                let snap = trainer.snapshot();
                println!("{}", serde_json::to_string_pretty(&snap.stats)?);
                println!("{}", serde_json::to_string_pretty(&snap.vocabulary)?);
            } else {
                println!("no checkpoint for {id}");
            }
        }
        Command::Compare { id1, id2 } => {
            let store = Store::open(&cli.data_dir)?;
            let p1 = store.latest_checkpoint(&id1)?.ok_or("missing checkpoint")?;
            let p2 = store.latest_checkpoint(&id2)?.ok_or("missing checkpoint")?;
            let mut a: Trainer = store.load_checkpoint(&p1)?;
            let mut b: Trainer = store.load_checkpoint(&p2)?;
            println!("{}", serde_json::to_string_pretty(&a.compare_latents(&mut b))?);
        }
    }
    Ok(())
}

fn set_status(dir: &PathBuf, id: &str, status: &str) -> Result<(), Box<dyn std::error::Error>> {
    let store = Store::open(dir)?;
    store.set_status(id, status)?;
    println!("{id} {status}");
    Ok(())
}
