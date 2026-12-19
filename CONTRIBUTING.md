# Contributing to BabelRadio

Thank you for interest in the substrate.

## Principles

1. **Hardware stays behind interfaces.** New radios implement `RadioBackend`. Do not special-case chipsets in core.
2. **No silent transmission.** Any path that can radiate must require explicit authorization.
3. **Determinism and provenance.** Record/replay and tests must remain reproducible.
4. **Typed errors.** Prefer `BabelRadioError` + `ErrorCode` over ad-hoc exceptions.
5. **No fake hardware.** Do not land placeholder “drivers” that claim to talk to real silicon without tests and a clear backend boundary.

## Development setup

```bash
git clone https://github.com/TheBabelDragon/BabelRadio.git
cd BabelRadio
python -m venv .venv
source .venv/bin/activate  # or Windows equivalent
pip install -e ".[dev]"
pytest -v
```

## Tests

All PRs must keep the suite green:

```bash
pytest -v
mypy src/babelradio
ruff check src tests examples
```

Add tests for new lifecycle transitions, frame invariants, and any replay-affecting change.

## Module ownership

| Area | Location |
|------|----------|
| Core contracts, frames, lifecycle, backends | `src/babelradio/core/` |
| PHY sample/symbol abstractions | `src/babelradio/phy/` |
| Sequencing, framing | `src/babelradio/link/` |
| Protocol adapters | `src/babelradio/protocol/` |
| Identity / auth interfaces | `src/babelradio/identity/` |
| Network abstractions | `src/babelradio/net/` |
| Capture / replay | `src/babelradio/trace/` |

## License

By contributing you agree that your contributions are licensed under the MIT License.
