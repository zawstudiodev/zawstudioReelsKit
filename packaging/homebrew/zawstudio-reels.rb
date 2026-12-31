class ZawstudioReels < Formula
  desc "Tools and agent skills for producing vertical 9:16 reels"
  homepage "https://github.com/zawstudiodev/zawstudioReelsKit"
  url "https://github.com/zawstudiodev/zawstudioReelsKit/archive/refs/tags/v0.3.5.tar.gz"
  sha256 "24ac965a79f40f7cb99abfd3d91bebdf326302d68b750edaca632938d645d0a8"
  license "MIT"

  depends_on "ffmpeg-full"
  depends_on "python@3.14"

  def install
    system Formula["python@3.14"].opt_bin/"python3.14", "-m", "venv", libexec
    system libexec/"bin/python", "-m", "pip", "install", "#{buildpath}[motion]"
    (bin/"reels").write_env_script libexec/"bin/reels", PATH: "#{Formula["ffmpeg-full"].opt_bin}:$PATH"
  end

  def caveats
    "Animated films also need Chromium: #{opt_libexec}/bin/playwright install chromium"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/reels version")
  end
end
