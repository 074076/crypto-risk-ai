# Dependency records

The [lockfile](../uv.lock) pins the platform-dependent runtime and test tools and records distribution hashes.
The following inventory was read from the installed wheel metadata on CPython 3.12.14 Linux. Different target platforms can select alternate versions or additional packages under the same lock. An unreported or ambiguous classifier requires reading the distribution's licence files before release.

| Package | Installed version | Declared licence |
| --- | --- | --- |
| altair | 6.4.0 | BSD-3-Clause |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| boolean.py | 5.0 | BSD-2-Clause |
| CacheControl | 0.15.0 | Apache-2.0 |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cryptorisk-ai | 0.1.0 | MIT |
| cyclonedx-python-lib | 11.14.0 | Apache Software License |
| defusedxml | 0.7.1 | Python Software Foundation License |
| duckdb | 1.5.6 | MIT |
| filelock | 4.4.2 | MIT |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.21 | BSD-3-Clause |
| iniconfig | 2.3.1 | MIT |
| itsdangerous | 2.2.0 | BSD License |
| Jinja2 | 3.1.6 | BSD License |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| license-expression | 30.4.4 | Apache-2.0 |
| markdown-it-py | 4.3.0 | MIT License |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mdurl | 0.1.2 | MIT License |
| msgpack | 1.2.4 | Apache-2.0 |
| narwhals | 2.31.0 | MIT |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| packageurl-python | 0.17.6 | MIT License |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.2 | BSD-3-Clause |
| pillow | 13.0.0 | MIT-CMU |
| pip | 26.3.1 | MIT |
| pip-requirements-parser | 32.0.1 | MIT |
| pip_api | 0.0.35 | Apache Software License |
| pip_audit | 2.10.1 | Apache Software License |
| platformdirs | 4.14.10 | MIT |
| plotly | 6.9.0 | MIT |
| pluggy | 1.7.0 | MIT License |
| protobuf | 7.37.0 | BSD-3-Clause |
| py-serializable | 2.2.0 | Apache Software License |
| pyarrow | 26.0.1 | Apache-2.0 |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pydeck | 0.9.3 | Apache-2.0 |
| Pygments | 2.21.0 | BSD-2-Clause |
| pyparsing | 3.3.3 | MIT |
| pytest | 9.2.0 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| referencing | 0.37.0 | MIT |
| requests | 2.34.2 | Apache Software License |
| rich | 15.0.0 | MIT License |
| rpds-py | 2026.9.1 | MIT |
| ruff | 0.17.6 | MIT |
| scipy | 1.18.1 | BSD-3-Clause (SciPy); retain bundled wheel notices |
| sortedcontainers | 2.4.0 | Apache Software License |
| starlette | 1.10.0 | BSD-3-Clause |
| streamlit | 1.68.0 | Apache-2.0 |
| tomli | 2.5.0 | MIT |
| tomli_w | 1.2.0 | MIT License |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.56.0 | BSD-3-Clause |
| watchdog | 7.1.1 | Apache-2.0 |
| websockets | 17.4 | BSD-3-Clause |

Build/bootstrap dependencies are pinned in [pyproject.toml](../pyproject.toml) and in the install instructions. uv 0.13.9, Hatchling 1.29.0, packaging 26.4, pathspec 1.1.1, pluggy 1.7.0 and trove-classifiers 2026.9.21.13 are used for reproducible bootstrap and local editable builds. uv is dual licensed under MIT or Apache-2.0. Hatchling is MIT, packaging is dual licensed under Apache-2.0 or BSD-2-Clause, pathspec uses MPL-2.0, pluggy uses MIT, and trove-classifiers uses Apache-2.0. Retain their upstream notices.

The software licence inventory is separate from market-data rights. Review all transitive notices and platform selections before public distribution. See [DATA_SOURCES.md](../DATA_SOURCES.md#provider-sign-off).
