// swift-tools-version: 6.0
// The local speech of the kit dictation: Whisper through WhisperKit, which the window part builds into its cache.
import PackageDescription

let package = Package(
  name: "listen",
  platforms: [.macOS(.v14)],
  dependencies: [.package(url: "https://github.com/argmaxinc/WhisperKit", exact: "1.1.1")],
  targets: [
    .executableTarget(
      name: "listen", dependencies: [.product(name: "WhisperKit", package: "WhisperKit")], path: "Sources")
  ],
  // WhisperKit is not Sendable, and one task at a time reads with it.
  swiftLanguageModes: [.v5]
)
