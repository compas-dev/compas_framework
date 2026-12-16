# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Added

### Changed

### Removed


## [0.2.0] 2026-12-16

### Added

- Verify the installed Framework wheel with published dependencies and geometry
  smoke tests on Linux, macOS, and Windows.

### Changed

- Coordinate the published releases of COMPAS 3, CGAL, OCCT, and libigl.
- Use compas-actions v2 for release preparation, verification, and publication.
- Base package-integration branches on `main` and admit packages after their
  compatible release passes integration checks.

### Removed

- Remove the old OCC backend, other companion packages, and host extras from
  the metapackage's dependency set. Install additional packages separately.

## [0.1.3] 2025-06-04

### Added

### Changed

* Changed `compas_notebook` to optional requirments.

### Removed


## [0.1.2] 2025-05-28

### Added

### Changed

### Removed


## [0.1.1] 2025-05-28

### Added

### Changed

### Removed
