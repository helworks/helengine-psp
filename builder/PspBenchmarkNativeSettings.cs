using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace helengine.psp.builder;

/// <summary>
/// Validates one explicit private benchmark request before any value reaches Make or its shell.
/// </summary>
internal static class PspBenchmarkNativeSettings {
    /// <summary>Limits this small build request independently of unreliable placeholder file-size metadata.</summary>
    const int MaximumConfigBytes = 65536;

    /// <summary>
    /// Returns no extra arguments for ordinary builds, or validated benchmark arguments for an explicit request.
    /// </summary>
    /// <returns>Ordered Make variables; the generated numeric and profiler policies remain authoritative.</returns>
    public static IReadOnlyList<string> ReadArguments() {
        string path = Environment.GetEnvironmentVariable("HELENGINE_PSP_BENCHMARK_CONFIG");
        if (string.IsNullOrEmpty(path)) {
            return [];
        }

        JsonDocument document;
        try {
            using FileStream stream = File.OpenRead(path);
            byte[] bytes = new byte[MaximumConfigBytes + 1];
            int count = 0;
            while (count < bytes.Length) {
                int read = stream.Read(bytes, count, bytes.Length - count);
                if (read == 0) { break; }
                count += read;
            }
            if (count > MaximumConfigBytes) {
                throw new InvalidOperationException("PSP benchmark configuration exceeds its byte limit.");
            }
            int prefix = count >= 3 && bytes[0] == 239 && bytes[1] == 187 && bytes[2] == 191 ? 3 : 0;
            document = JsonDocument.Parse(new ReadOnlyMemory<byte>(bytes, prefix, count - prefix));
        } catch (Exception exception) when (exception is JsonException || exception is IOException || exception is UnauthorizedAccessException) {
            throw new InvalidOperationException("Cannot read the explicit PSP benchmark configuration.", exception);
        }

        using (document) {
            JsonElement root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object) {
                throw new InvalidOperationException("PSP benchmark configuration must be an object.");
            }
            HashSet<string> names = new HashSet<string>(StringComparer.Ordinal);
            foreach (JsonProperty property in root.EnumerateObject()) {
                if (!names.Add(property.Name)) {
                    throw new InvalidOperationException("Duplicate PSP benchmark property: " + property.Name);
                }
            }

            string mode = GetToken(root, "mode");
            if (mode != "baseline" && mode != "trace") {
                throw new InvalidOperationException("PSP benchmark mode must be baseline or trace.");
            }
            string scene = GetToken(root, "scene");
            string sceneId = GetToken(root, "scene_guid");
            string captureId = GetToken(root, "capture_id");
            uint warmup = GetUInt32(root, "warmup_app_frames");
            uint frames = GetUInt32(root, "requested_app_frames");
            uint iteration = GetUInt32(root, "iteration");
            if (frames == 0 || frames > (mode == "baseline" ? 30u : 3u)) {
                throw new InvalidOperationException("PSP benchmark frame request exceeds its fixed storage.");
            }

            return [
                "HELENGINE_PSP_BENCHMARK_MODE=" + mode,
                "HELENGINE_PSP_BENCHMARK_SCENE=" + scene,
                "HELENGINE_PSP_BENCHMARK_SCENE_ID=" + sceneId,
                "HELENGINE_PSP_BENCHMARK_CAPTURE_ID=" + captureId,
                "HELENGINE_PSP_BENCHMARK_WARMUP=" + warmup.ToString(CultureInfo.InvariantCulture),
                "HELENGINE_PSP_BENCHMARK_FRAMES=" + frames.ToString(CultureInfo.InvariantCulture),
                "HELENGINE_PSP_BENCHMARK_ITERATION=" + iteration.ToString(CultureInfo.InvariantCulture)
            ];
        }
    }

    /// <summary>Reads an ASCII token that is safe in the existing Make and CMake command flow.</summary>
    /// <param name="root">Configuration object.</param>
    /// <param name="name">Required property name.</param>
    /// <returns>The validated token.</returns>
    static string GetToken(JsonElement root, string name) {
        if (!root.TryGetProperty(name, out JsonElement value) || value.ValueKind != JsonValueKind.String) {
            throw new InvalidOperationException("Missing PSP benchmark token: " + name);
        }
        string token = value.GetString();
        if (token == null || !Regex.IsMatch(token, "\\A[A-Za-z0-9_.-]{1,80}\\z", RegexOptions.CultureInvariant)) {
            throw new InvalidOperationException("Invalid PSP benchmark token: " + name);
        }
        return token;
    }

    /// <summary>Reads an exact unsigned configuration integer without accepting floating point values.</summary>
    /// <param name="root">Configuration object.</param>
    /// <param name="name">Required property name.</param>
    /// <returns>The validated unsigned integer.</returns>
    static uint GetUInt32(JsonElement root, string name) {
        if (!root.TryGetProperty(name, out JsonElement value) || value.ValueKind != JsonValueKind.Number || !value.TryGetUInt32(out uint result)) {
            throw new InvalidOperationException("Invalid PSP benchmark uint32: " + name);
        }
        return result;
    }
}
