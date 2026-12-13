# Babel

Исследовательская платформа для изучения возникновения языка у искусственных агентов. Агенты обучаются с нуля: без человеческих текстов, предобученных моделей и заранее заданной семантики сообщений.

## Сборка

Нужен Rust stable и Cargo. Для запуска готовой программы Node.js, Python и Docker не требуются.

```bash
cd babel-civilizations
cargo build --release
```

На этой машине, если активен Rust 1.83, используйте установленный stable:

```bash
cargo +stable build --release
```

## Запуск

```bash
./target/release/babel serve
./target/release/babel run experiments/e01.toml --steps 120000
./target/release/babel benchmark
```

Сервер слушает `0.0.0.0:8787` и печатает локальный адрес, адреса локальной сети и токен администратора. Интерфейс на русском языке.

## Документация

- [SPEC.md](SPEC.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [RESEARCH.md](RESEARCH.md)
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)
- [EXPERIMENTS.md](EXPERIMENTS.md)
- [BENCHMARKS.md](BENCHMARKS.md)
- [PROGRESS.md](PROGRESS.md)
- [docs/macos.md](docs/macos.md)
