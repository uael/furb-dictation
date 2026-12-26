// swift-tools-version: 6.0
// The speech of this Mac for the kit dictation. hear.py builds it once, in ~/.cache/furb-dictation, when a person turns kits.dictation.local on.
import PackageDescription

let package = Package(
  name: "listen",
  platforms: [.macOS(.v14)],
  dependencies: [.package(url: "https://github.com/argmaxinc/WhisperKit", exact: "1.1.1")],
  targets: [.executableTarget(name: "listen", dependencies: [.product(name: "WhisperKit", package: "WhisperKit")], path: "Sources")],
  swiftLanguageModes: [.v5]  // WhisperKit is not Sendable, and one task at a time uses it
)
