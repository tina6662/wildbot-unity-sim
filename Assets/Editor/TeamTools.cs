using System.IO;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

/// <summary>開發工具：匯出場地幾何、從命令列進入 Play。不修改任務場景。</summary>
public static class TeamTools
{
    private const string Task1 = "Assets/Scenes/Task1_Panda.unity";
    private const string Task23 = "Assets/Scenes/Task2_3_BridgeDoor.unity";

    [MenuItem("Tools/Team/Play Task 1")]
    public static void PlayTask1() { Play(Task1); }

    [MenuItem("Tools/Team/Play Task 2+3")]
    public static void PlayTask23() { Play(Task23); }

    private static void Play(string path)
    {
        EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
        EditorApplication.isPlaying = true;
    }

    [MenuItem("Tools/Team/Dump Geometry")]
    public static void DumpGeometry()
    {
        string dir = Path.Combine(Application.dataPath, "../wildbot_workspace/team/output");
        Directory.CreateDirectory(dir);
        foreach (string path in new[] { Task1, Task23 })
        {
            Scene scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
            Physics.SyncTransforms();
            StringBuilder text = new StringBuilder("path\tlayer\ttype\tcx\tcy\tcz\tsx\tsy\tsz\n");
            foreach (GameObject root in scene.GetRootGameObjects())
                foreach (Collider c in root.GetComponentsInChildren<Collider>())
                {
                    Bounds b = c.bounds;
                    text.AppendLine(string.Join("\t", PathOf(c.transform),
                        LayerMask.LayerToName(c.gameObject.layer), c.GetType().Name,
                        F(b.center.x), F(b.center.y), F(b.center.z), F(b.size.x), F(b.size.y), F(b.size.z)));
                }
            File.WriteAllText(Path.Combine(dir, "geometry_" + scene.name + ".tsv"), text.ToString());
        }
    }

    private static string F(float v)
    {
        return v.ToString("F3", System.Globalization.CultureInfo.InvariantCulture);
    }

    private static string PathOf(Transform t)
    {
        return t.parent == null ? t.name : PathOf(t.parent) + "/" + t.name;
    }
}
