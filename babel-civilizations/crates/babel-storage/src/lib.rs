use std::fs;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

use babel_core::config::ExperimentConfig;
use babel_core::error::{Error, Result};
use rusqlite::{params, Connection};
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ExperimentRecord {
    pub id: String,
    pub name: String,
    pub scenario: String,
    pub seed: u64,
    pub config_toml: String,
    pub engine_version: String,
    pub commit_hash: String,
    pub started_at: String,
    pub status: String,
    pub intervened: bool,
    pub parent_id: Option<String>,
}

pub struct Store {
    pub root: PathBuf,
    conn: Connection,
}

impl Store {
    pub fn open(root: impl AsRef<Path>) -> Result<Self> {
        let root = root.as_ref().to_path_buf();
        fs::create_dir_all(&root)?;
        let conn = Connection::open(root.join("babel.sqlite"))
            .map_err(|e| Error::msg(e.to_string()))?;
        conn.execute_batch(
            "
            CREATE TABLE IF NOT EXISTS experiments (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                scenario TEXT NOT NULL,
                seed INTEGER NOT NULL,
                config_toml TEXT NOT NULL,
                engine_version TEXT NOT NULL,
                commit_hash TEXT NOT NULL,
                started_at TEXT NOT NULL,
                status TEXT NOT NULL,
                intervened INTEGER NOT NULL,
                parent_id TEXT
            );
            CREATE TABLE IF NOT EXISTS metrics (
                experiment_id TEXT NOT NULL,
                step INTEGER NOT NULL,
                name TEXT NOT NULL,
                value REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS interventions (
                experiment_id TEXT NOT NULL,
                at TEXT NOT NULL,
                kind TEXT NOT NULL,
                detail TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS checkpoints (
                experiment_id TEXT NOT NULL,
                step INTEGER NOT NULL,
                path TEXT NOT NULL,
                created_at TEXT NOT NULL,
                size_bytes INTEGER NOT NULL
            );
            ",
        )
        .map_err(|e| Error::msg(e.to_string()))?;
        Ok(Self { root, conn })
    }

    pub fn insert_experiment(&self, record: &ExperimentRecord) -> Result<()> {
        self.conn
            .execute(
                "INSERT OR REPLACE INTO experiments
                (id, name, scenario, seed, config_toml, engine_version, commit_hash, started_at, status, intervened, parent_id)
                VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11)",
                params![
                    record.id,
                    record.name,
                    record.scenario,
                    record.seed as i64,
                    record.config_toml,
                    record.engine_version,
                    record.commit_hash,
                    record.started_at,
                    record.status,
                    record.intervened as i64,
                    record.parent_id,
                ],
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        fs::create_dir_all(self.experiment_dir(&record.id))?;
        Ok(())
    }

    pub fn set_status(&self, id: &str, status: &str) -> Result<()> {
        self.conn
            .execute(
                "UPDATE experiments SET status = ?1 WHERE id = ?2",
                params![status, id],
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        Ok(())
    }

    pub fn mark_intervened(&self, id: &str) -> Result<()> {
        self.conn
            .execute(
                "UPDATE experiments SET intervened = 1 WHERE id = ?1",
                params![id],
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        Ok(())
    }

    pub fn list(&self) -> Result<Vec<ExperimentRecord>> {
        let mut stmt = self
            .conn
            .prepare(
                "SELECT id, name, scenario, seed, config_toml, engine_version, commit_hash, started_at, status, intervened, parent_id
                 FROM experiments ORDER BY started_at DESC",
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        let rows = stmt
            .query_map([], |row| {
                Ok(ExperimentRecord {
                    id: row.get(0)?,
                    name: row.get(1)?,
                    scenario: row.get(2)?,
                    seed: row.get::<_, i64>(3)? as u64,
                    config_toml: row.get(4)?,
                    engine_version: row.get(5)?,
                    commit_hash: row.get(6)?,
                    started_at: row.get(7)?,
                    status: row.get(8)?,
                    intervened: row.get::<_, i64>(9)? != 0,
                    parent_id: row.get(10)?,
                })
            })
            .map_err(|e| Error::msg(e.to_string()))?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row.map_err(|e| Error::msg(e.to_string()))?);
        }
        Ok(out)
    }

    pub fn get(&self, id: &str) -> Result<ExperimentRecord> {
        self.list()?
            .into_iter()
            .find(|r| r.id == id)
            .ok_or_else(|| Error::NotFound(id.to_string()))
    }

    pub fn add_metric(&self, id: &str, step: u64, name: &str, value: f32) -> Result<()> {
        self.conn
            .execute(
                "INSERT INTO metrics (experiment_id, step, name, value) VALUES (?1, ?2, ?3, ?4)",
                params![id, step as i64, name, value as f64],
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        Ok(())
    }

    pub fn metrics(&self, id: &str) -> Result<Vec<(u64, String, f32)>> {
        let mut stmt = self
            .conn
            .prepare("SELECT step, name, value FROM metrics WHERE experiment_id = ?1 ORDER BY step")
            .map_err(|e| Error::msg(e.to_string()))?;
        let rows = stmt
            .query_map(params![id], |row| {
                Ok((
                    row.get::<_, i64>(0)? as u64,
                    row.get::<_, String>(1)?,
                    row.get::<_, f64>(2)? as f32,
                ))
            })
            .map_err(|e| Error::msg(e.to_string()))?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row.map_err(|e| Error::msg(e.to_string()))?);
        }
        Ok(out)
    }

    pub fn add_intervention(&self, id: &str, kind: &str, detail: &str) -> Result<()> {
        self.conn
            .execute(
                "INSERT INTO interventions (experiment_id, at, kind, detail) VALUES (?1, ?2, ?3, ?4)",
                params![id, babel_core::now_rfc3339(), kind, detail],
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        self.mark_intervened(id)?;
        Ok(())
    }

    pub fn interventions(&self, id: &str) -> Result<Vec<(String, String, String)>> {
        let mut stmt = self
            .conn
            .prepare("SELECT at, kind, detail FROM interventions WHERE experiment_id = ?1 ORDER BY at")
            .map_err(|e| Error::msg(e.to_string()))?;
        let rows = stmt
            .query_map(params![id], |row| Ok((row.get(0)?, row.get(1)?, row.get(2)?)))
            .map_err(|e| Error::msg(e.to_string()))?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row.map_err(|e| Error::msg(e.to_string()))?);
        }
        Ok(out)
    }

    pub fn experiment_dir(&self, id: &str) -> PathBuf {
        self.root.join("experiments").join(id)
    }

    pub fn save_checkpoint<T: Serialize>(&self, id: &str, step: u64, value: &T, keep: usize) -> Result<PathBuf> {
        self.ensure_disk()?;
        let dir = self.experiment_dir(id).join("checkpoints");
        fs::create_dir_all(&dir)?;
        let path = dir.join(format!("step-{step}.ckpt.zst"));
        let bytes = bincode::serialize(value).map_err(|e| Error::msg(e.to_string()))?;
        let compressed = zstd::encode_all(bytes.as_slice(), 3).map_err(|e| Error::msg(e.to_string()))?;
        fs::write(&path, &compressed)?;
        self.conn
            .execute(
                "INSERT INTO checkpoints (experiment_id, step, path, created_at, size_bytes) VALUES (?1, ?2, ?3, ?4, ?5)",
                params![id, step as i64, path.to_string_lossy(), babel_core::now_rfc3339(), compressed.len() as i64],
            )
            .map_err(|e| Error::msg(e.to_string()))?;
        self.rotate(id, keep)?;
        Ok(path)
    }

    pub fn load_checkpoint<T: for<'de> Deserialize<'de>>(&self, path: &Path) -> Result<T> {
        let bytes = fs::read(path)?;
        let decoded = zstd::decode_all(bytes.as_slice()).map_err(|e| Error::msg(e.to_string()))?;
        bincode::deserialize(&decoded).map_err(|e| Error::msg(e.to_string()))
    }

    pub fn latest_checkpoint(&self, id: &str) -> Result<Option<PathBuf>> {
        let dir = self.experiment_dir(id).join("checkpoints");
        if !dir.exists() {
            return Ok(None);
        }
        let mut files: Vec<PathBuf> = fs::read_dir(&dir)?
            .filter_map(|e| e.ok().map(|e| e.path()))
            .filter(|p| p.extension().and_then(|s| s.to_str()) == Some("zst"))
            .collect();
        files.sort_by_key(|path| checkpoint_step(path));
        Ok(files.pop())
    }

    fn rotate(&self, id: &str, keep: usize) -> Result<()> {
        let dir = self.experiment_dir(id).join("checkpoints");
        if !dir.exists() {
            return Ok(());
        }
        let mut files: Vec<PathBuf> = fs::read_dir(&dir)?
            .filter_map(|e| e.ok().map(|e| e.path()))
            .collect();
        files.sort_by_key(|path| checkpoint_step(path));
        if files.len() > keep.max(1) {
            for path in files.iter().take(files.len() - keep.max(1)) {
                let _ = fs::remove_file(path);
            }
        }
        Ok(())
    }

    pub fn write_report(&self, id: &str, text: &str) -> Result<PathBuf> {
        let path = self.experiment_dir(id).join("report.md");
        fs::create_dir_all(self.experiment_dir(id))?;
        fs::write(&path, text)?;
        Ok(path)
    }

    pub fn export_archive(&self, id: &str, dest: &Path) -> Result<()> {
        let dir = self.experiment_dir(id);
        let mut tar = Vec::new();
        if dir.exists() {
            add_dir(&mut tar, &dir, &dir)?;
        }
        let record = self.get(id)?;
        append_tar(&mut tar, "experiment.json", &serde_json::to_vec_pretty(&record).unwrap_or_default());
        let metrics = self.metrics(id)?;
        append_tar(&mut tar, "metrics.json", &serde_json::to_vec(&metrics).unwrap_or_default());
        append_tar(&mut tar, "config.toml", record.config_toml.as_bytes());
        tar.extend_from_slice(&[0u8; 1024]);
        let compressed = zstd::encode_all(tar.as_slice(), 5).map_err(|e| Error::msg(e.to_string()))?;
        if let Some(parent) = dest.parent() {
            fs::create_dir_all(parent)?;
        }
        fs::write(dest, compressed)?;
        Ok(())
    }

    pub fn import_archive(&self, archive: &Path) -> Result<String> {
        let bytes = fs::read(archive)?;
        let tar = zstd::decode_all(bytes.as_slice()).map_err(|e| Error::msg(e.to_string()))?;
        let files = read_tar(&tar)?;
        let record_bytes = files
            .iter()
            .find(|(n, _)| n == "experiment.json")
            .map(|(_, b)| b.clone())
            .ok_or_else(|| Error::msg("archive missing experiment.json"))?;
        let mut record: ExperimentRecord =
            serde_json::from_slice(&record_bytes).map_err(|e| Error::msg(e.to_string()))?;
        if self.get(&record.id).is_ok() {
            record.id = babel_core::new_id();
        }
        record.status = "imported".into();
        self.insert_experiment(&record)?;
        let dir = self.experiment_dir(&record.id);
        for (name, data) in files {
            if name == "experiment.json" || name.contains("..") {
                continue;
            }
            let path = dir.join(&name);
            if let Some(parent) = path.parent() {
                fs::create_dir_all(parent)?;
            }
            fs::write(path, data)?;
        }
        Ok(record.id)
    }

    pub fn ensure_disk(&self) -> Result<()> {
        let usage = dir_size(&self.root)?;
        if usage > 8 * 1024 * 1024 * 1024 {
            return Err(Error::Disk("data directory exceeds the configured limit".into()));
        }
        Ok(())
    }

    pub fn disk_usage(&self) -> u64 {
        dir_size(&self.root).unwrap_or(0)
    }

    pub fn ensure_token(&self) -> Result<String> {
        let path = self.root.join("admin.token");
        if path.exists() {
            return Ok(fs::read_to_string(path)?.trim().to_string());
        }
        let mut bytes = [0u8; 24];
        if let Ok(mut file) = fs::File::open("/dev/urandom") {
            let _ = file.read_exact(&mut bytes);
        } else {
            let now = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(1);
            for (i, b) in bytes.iter_mut().enumerate() {
                *b = ((now >> ((i % 8) * 8)) as u8).wrapping_add(i as u8 * 17);
            }
        }
        let token = bytes.iter().map(|b| format!("{b:02x}")).collect::<String>();
        fs::write(&path, &token)?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = fs::set_permissions(&path, fs::Permissions::from_mode(0o600));
        }
        Ok(token)
    }

    pub fn config_of(&self, id: &str) -> Result<ExperimentConfig> {
        let record = self.get(id)?;
        ExperimentConfig::from_toml(&record.config_toml)
    }
}

fn dir_size(path: &Path) -> Result<u64> {
    if !path.exists() {
        return Ok(0);
    }
    let mut total = 0;
    if path.is_file() {
        return Ok(path.metadata()?.len());
    }
    for entry in fs::read_dir(path)? {
        let entry = entry?;
        total += dir_size(&entry.path())?;
    }
    Ok(total)
}

fn add_dir(tar: &mut Vec<u8>, root: &Path, dir: &Path) -> Result<()> {
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        let path = entry.path();
        if path.is_dir() {
            add_dir(tar, root, &path)?;
        } else {
            let rel = path.strip_prefix(root).unwrap_or(&path);
            let data = fs::read(&path)?;
            append_tar(tar, &rel.to_string_lossy(), &data);
        }
    }
    Ok(())
}

fn append_tar(tar: &mut Vec<u8>, name: &str, data: &[u8]) {
    let mut header = [0u8; 512];
    let name_bytes = name.as_bytes();
    let n = name_bytes.len().min(100);
    header[..n].copy_from_slice(&name_bytes[..n]);
    write_octal(&mut header[100..108], 0o644);
    write_octal(&mut header[108..116], 0);
    write_octal(&mut header[116..124], 0);
    write_octal(&mut header[124..136], data.len() as u64);
    write_octal(&mut header[136..148], 0);
    header[156] = b'0';
    header[257..263].copy_from_slice(b"ustar\0");
    header[263..265].copy_from_slice(b"00");
    let mut sum = 0u32;
    for (i, b) in header.iter().enumerate() {
        sum += if (148..156).contains(&i) { 32 } else { *b as u32 };
    }
    let chk = format!("{sum:06o}\0 ");
    header[148..156].copy_from_slice(chk.as_bytes());
    tar.extend_from_slice(&header);
    tar.extend_from_slice(data);
    let pad = (512 - (data.len() % 512)) % 512;
    tar.extend(std::iter::repeat(0u8).take(pad));
}

fn write_octal(slot: &mut [u8], value: u64) {
    let text = format!("{value:0width$o}", width = slot.len() - 1);
    slot[..text.len()].copy_from_slice(text.as_bytes());
    slot[slot.len() - 1] = 0;
}

fn read_tar(tar: &[u8]) -> Result<Vec<(String, Vec<u8>)>> {
    let mut out = Vec::new();
    let mut offset = 0;
    while offset + 512 <= tar.len() {
        let header = &tar[offset..offset + 512];
        if header.iter().all(|b| *b == 0) {
            break;
        }
        let name = String::from_utf8_lossy(&header[..100])
            .trim_end_matches('\0')
            .trim()
            .to_string();
        let size_text = String::from_utf8_lossy(&header[124..136]);
        let size = u64::from_str_radix(size_text.trim_matches(|c| c == '\0' || c == ' ').trim(), 8).unwrap_or(0) as usize;
        offset += 512;
        if offset + size > tar.len() {
            break;
        }
        out.push((name, tar[offset..offset + size].to_vec()));
        offset += size;
        offset += (512 - (size % 512)) % 512;
    }
    Ok(out)
}

fn checkpoint_step(path: &Path) -> u64 {
    path.file_name()
        .and_then(|name| name.to_str())
        .and_then(|name| name.strip_prefix("step-"))
        .and_then(|name| name.split('.').next())
        .and_then(|name| name.parse().ok())
        .unwrap_or(0)
}

pub fn write_bytes(path: &Path, data: &[u8]) -> Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let mut file = fs::File::create(path)?;
    file.write_all(data)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checkpoint_roundtrip_and_export() {
        let dir = std::env::temp_dir().join(format!("babel-store-{}", babel_core::new_id()));
        let store = Store::open(&dir).unwrap();
        let record = ExperimentRecord {
            id: "exp1".into(),
            name: "demo".into(),
            scenario: "emergent_naming".into(),
            seed: 1,
            config_toml: "x = 1".into(),
            engine_version: "0.1.0".into(),
            commit_hash: "test".into(),
            started_at: babel_core::now_rfc3339(),
            status: "running".into(),
            intervened: false,
            parent_id: None,
        };
        store.insert_experiment(&record).unwrap();
        let payload = vec![1.0f32, 2.0, 3.5];
        let path = store.save_checkpoint("exp1", 10, &payload, 3).unwrap();
        let loaded: Vec<f32> = store.load_checkpoint(&path).unwrap();
        assert_eq!(loaded, payload);
        let archive = dir.join("exp1.tar.zst");
        store.export_archive("exp1", &archive).unwrap();
        let imported = store.import_archive(&archive).unwrap();
        assert!(!imported.is_empty());
        let _ = fs::remove_dir_all(dir);
    }

    #[test]
    fn latest_checkpoint_uses_numeric_step() {
        let dir = std::env::temp_dir().join(format!("babel-ckpt-{}", babel_core::new_id()));
        let store = Store::open(&dir).unwrap();
        let record = ExperimentRecord {
            id: "exp2".into(),
            name: "demo".into(),
            scenario: "emergent_naming".into(),
            seed: 1,
            config_toml: "x = 1".into(),
            engine_version: "0.1.0".into(),
            commit_hash: "test".into(),
            started_at: babel_core::now_rfc3339(),
            status: "running".into(),
            intervened: false,
            parent_id: None,
        };
        store.insert_experiment(&record).unwrap();
        for step in [80000u64, 96000, 100000, 180000] {
            store.save_checkpoint("exp2", step, &vec![step as f32], 5).unwrap();
        }
        let latest = store.latest_checkpoint("exp2").unwrap().unwrap();
        let loaded: Vec<f32> = store.load_checkpoint(&latest).unwrap();
        assert_eq!(loaded, vec![180000.0]);
        let _ = fs::remove_dir_all(dir);
    }
}
