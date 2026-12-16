import io.github.iu0302.rankdiff.Ranking;
import java.io.IOException;
import java.nio.file.Path;
import java.util.List;

/** Try the packaged JAR without either framework or a retrieval service. */
public class ExportRun {
    record Hit(String parentId, String text) {}

    public static void main(String[] args) throws IOException {
        Path output = Path.of(args.length == 0 ? "run.jsonl" : args[0]);
        var matches = List.of(
                new Hit("backup-guide", "Step one"),
                new Hit("backup-guide", "Step two"),
                new Hit("storage", "Where to find the archive"));
        Ranking.write(output, List.of(
                Ranking.capture("backup", matches, Hit::parentId),
                new Ranking("reset-password", List.of("accounts", "login")),
                new Ranking("stream", List.of("sse", "api"))));
    }
}
