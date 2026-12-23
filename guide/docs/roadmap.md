# DASMixer development roadmap

The diagram below shows the feature planned with estimation of release version and date. This list is not the authors commitment as some features can be considered more urgent than planned.

```mermaid
---
config:
  theme: 'forest'
---

timeline TD
title DASMixer roadmap
section Q1-Q2 2027
    0.7.6 : Flet update
          : autotesting, CI/CD overhaul
          : Mzid and MzML import and export
    0.7.7 : extended FC/p-val report for multiple LFQ
          : peptidoform statistics
          : Project templates, default settings for tools
    0.7.8 : SQLite project console
          : CLI overhaul, interactive modes
          : Automatic .fasta download and import
    0.8.0 : UI overhaul, pipeline management
          : Shipment as MacOS and Linux bundles
          : processing plugins support
section Q3-Q4 2027
    0.9.0 : Localization and internalization support
          : Separate format and sequence parsers
          
    1.0.0 : Optimization and polishing
```