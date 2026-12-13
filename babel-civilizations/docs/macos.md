# macOS

## Install

```bash
cd babel-civilizations
./scripts/install.sh
```

## Run

```bash
./scripts/run.sh
```

The server prints local and LAN addresses. Open `http://localhost:8787`.

## Local network

Allow incoming connections for the `babel` binary in the macOS firewall if other devices should open the interface. The server binds `0.0.0.0:8787` and, by default, accepts only loopback and private-network clients. It does not configure port forwarding.

From another device on the same network, open the LAN URL printed at startup.

## Background launch

Copy `scripts/com.babel.civilizations.plist` to `~/Library/LaunchAgents/` after placing the binary at the path named in the plist, then:

```bash
launchctl load ~/Library/LaunchAgents/com.babel.civilizations.plist
```

## Backup

```bash
./scripts/backup.sh
```

## Update

```bash
./scripts/update.sh
```

The `data` directory is not replaced.

## Remove

```bash
./scripts/uninstall.sh
./scripts/uninstall.sh --purge-data
```
