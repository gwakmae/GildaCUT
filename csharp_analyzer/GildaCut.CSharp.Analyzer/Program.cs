using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.MSBuild;
using Microsoft.Build.Locator;
using System.Linq;

// GildaCut C# 분석 헬퍼 최종 버전 (JSON 파일 출력 방식)

try
{
    var instance = MSBuildLocator.QueryVisualStudioInstances().OrderByDescending(i => i.Version).FirstOrDefault();
    if (instance == null) throw new InvalidOperationException("No MSBuild instances found.");
    MSBuildLocator.RegisterInstance(instance);
}
catch (Exception ex)
{
    Console.Error.WriteLine($"[C# ERROR] Failed to register MSBuild instance: {ex.Message}");
}

if (args.Length < 2)
{
    Console.Error.WriteLine("[C# ERROR] Requires two arguments: <project_or_solution_path> <output_json_path>");
    return 1;
}
var projectOrSolutionPath = args[0];
var outputJsonPath = args[1];

if (!File.Exists(projectOrSolutionPath))
{
    Console.Error.WriteLine($"[C# ERROR] File not found at '{projectOrSolutionPath}'");
    return 1;
}

try
{
    await RunAnalysis(projectOrSolutionPath, outputJsonPath);
    return 0;
}
catch (Exception ex)
{
    Console.Error.WriteLine($"[C# FATAL] Analysis failed: {ex.GetType().Name}: {ex.Message}");
    return 1;
}

static async Task RunAnalysis(string path, string outputPath)
{
    using var workspace = MSBuildWorkspace.Create();
    workspace.WorkspaceFailed += (s, e) => Console.Error.WriteLine($"[C# WORKSPACE ERROR] {e.Diagnostic}");
    
    var projects = new List<Project>();
    if (path.EndsWith(".sln", StringComparison.OrdinalIgnoreCase))
    {
        var solution = await workspace.OpenSolutionAsync(path, new ConsoleProgressReporter());
        projects.AddRange(solution.Projects);
    }
    else
    {
        var project = await workspace.OpenProjectAsync(path, new ConsoleProgressReporter());
        projects.Add(project);
    }

    var dependentsMap = new Dictionary<string, HashSet<string>>(StringComparer.OrdinalIgnoreCase);

    foreach (var project in projects)
    {
        var compilation = await project.GetCompilationAsync();
        if (compilation == null) continue;

        foreach (var document in project.Documents)
        {
            var sourcePath = document.FilePath;
            if (string.IsNullOrEmpty(sourcePath)) continue;

            var model = await document.GetSemanticModelAsync();
            if (model == null) continue;
            
            var syntaxRoot = await document.GetSyntaxRootAsync();
            if (syntaxRoot == null) continue;

            foreach (var node in syntaxRoot.DescendantNodes())
            {
                var symbol = model.GetSymbolInfo(node).Symbol;
                if (symbol?.Locations.FirstOrDefault() is Location loc && !loc.IsInMetadata && loc.SourceTree?.FilePath is string targetPath)
                {
                    if (!string.IsNullOrEmpty(targetPath) && !sourcePath.Equals(targetPath, StringComparison.OrdinalIgnoreCase))
                    {
                        if (!dependentsMap.ContainsKey(targetPath))
                        {
                            dependentsMap[targetPath] = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                        }
                        dependentsMap[targetPath].Add(sourcePath);
                    }
                }
            }
        }
    }
    
    var result = new
    {
        DependentsCount = dependentsMap.ToDictionary(kvp => kvp.Key, kvp => kvp.Value.Count),
        Dependencies = dependentsMap.SelectMany(kvp => kvp.Value.Select(source => new { Source = source, Target = kvp.Key })).ToList()
    };
    
    var jsonOptions = new JsonSerializerOptions { WriteIndented = false, PropertyNamingPolicy = JsonNamingPolicy.CamelCase };
    var jsonOutput = JsonSerializer.Serialize(result, jsonOptions);
    
    // ✨ 핵심 변경: 결과를 화면이 아닌 파일에 저장
    File.WriteAllText(outputPath, jsonOutput);
    Console.Error.WriteLine($"[C# DEBUG] Analysis successful. Result written to {outputPath}");
}

class ConsoleProgressReporter : IProgress<ProjectLoadProgress>
{
    public void Report(ProjectLoadProgress loadProgress) 
    {
        Console.Error.WriteLine($"[C# PROGRESS] {Path.GetFileName(loadProgress.FilePath)}");
    }
}