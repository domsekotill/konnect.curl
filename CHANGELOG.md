Changelog
=========


0.4.0 (unreleased)
------------------

### Added

- New asyncio and trio stream wrappers (#21)


0.3.2 (2026-12-31)
------------------

### Fixed

- Fix an issue with stream pausing and continuing when reading an empty response body


0.3.1 (2026-10-15)
------------------

Re-upload of 0.3.0 with the correct type stubs


0.3.0 (2026-10-11)
------------------

_Yanked from PyPI due to type stub package being out-of-sync with the primary package._

### Added

- New class `konnect.curl.Url` (#11)
- New methods on `konnect.curl.Multi`: `get_send_stream` and `get_receive_stream` (#7, #2)

### Changed

- Minimum Python version is now 3.13
- Renamed `konnect.curl.abc.RequestProtocol` to `Request` (#19)
- Removed `konnect.curl.requests.Request` (#19)
- Removed "docs" optional extra dependencies; these are in fact development dependencies 
  (#18)
- Changed return of `konnect.curl.certificates.Certificate.fingerprint()` to a hashlib 
  object (#15, #9)

### Deprecated

- The `ConfigHandle.pause()` method is deprecated in favour of using streams from `Multi`.


0.2.5 (2026-09-04)
------------------

### Added

- Alias the return types of .certificates.detect functions and export from .certificates (#12)
    
### Fixed

- Fix CA certificates not being accepted due to not having private keys (#13)


0.2.4 (2026-04-14)
------------------

### Added

- Significant documentation additions and improvements

### Fixed

- Ensure individual request handles are closed when completed


0.2.3 (2026-01-20)
------------------

### Fixed

- Add missing export of `CommonEncodedSource` from .certificates


0.2.2 (2026-01-20)
------------------

### Added

- Add client and CA certificate support, for some backends


0.2.1 (2025-04-15)
------------------

### Fixed

- Fix a timer issue which was causing busy looping
- Fix a socket/file-descriptor issue, possibly affecting C-ares enabled builds of Curl


0.2.0 (2024-12-03)
------------------

### Changed

- Decouple request protocol methods' signatures from Pycurl
- Rename `has_response` and `response` to `has_update` and `get_update` respectively
- Differentiate between the return types of `get_update` (previously `update`) and `completed`
- Use the new, independent `kodo.quantities` package for time quantities
