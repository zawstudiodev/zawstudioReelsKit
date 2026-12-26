class Reelskit < Formula
  include Language::Python::Virtualenv

  desc "Make vertical 9:16 reels on your own computer"
  homepage "https://github.com/zawstudiodev/zawstudioReelsKit"
  url "$wheel_url", using: :nounzip
  sha256 "$wheel_sha256"
  license "MIT"

  depends_on arch: :arm64
  depends_on "ffmpeg-full"
  depends_on :macos
  depends_on "numpy"
  depends_on "python@3.14"
  depends_on "scipy"

$resources
  def install
    venv = virtualenv_create(libexec, "python3.14")
    resources.each do |package|
      package.stage { venv.pip_install Pathname.pwd/package.downloader.basename }
    end
    venv.pip_install buildpath/File.basename(stable.url)
    (libexec/"reels-bundle.txt").write "This folder belongs to Homebrew. Update it with brew upgrade.\n"
    path = "#{formula_opt_bin("ffmpeg-full")}:$$PATH"
    (bin/"reels").write_env_script libexec/"bin/reels", PATH: path
  end

  def caveats
    <<~TEXT
      Create a folder with a first film and get Chromium for animations:
        reels setup films
    TEXT
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/reels version")
    system bin/"reels", "init", "demo"
    system bin/"reels", "check", "work/projects/demo"
  end
end
