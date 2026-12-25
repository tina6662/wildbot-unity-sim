using System;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

/// <summary>
/// 評估用紀錄器：把模擬真值寫到檔案，供事後判定任務是否成功。
/// 只有設定環境變數 WILDBOT_TRUTH_LOG 時才啟用；控制程式不讀取此檔。
/// </summary>
public class TeamTruthLogger : MonoBehaviour
{
    private StreamWriter writer;
    private float next;
    private SmartGrabber[] pandas;
    private ArticulationBody[] bodies;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    private static void Install()
    {
        // 場景沒有烘焙光照資料，背光面可能全黑；進入 Play 時補算天空環境光
        DynamicGI.UpdateEnvironment();
        string path = Environment.GetEnvironmentVariable("WILDBOT_TRUTH_LOG");
        if (string.IsNullOrEmpty(path))
            return;
        TeamTruthLogger logger = new GameObject("TeamTruthLogger").AddComponent<TeamTruthLogger>();
        logger.writer = new StreamWriter(path, false) { AutoFlush = true };
    }

    private Collider[] claws;

    private void Start()
    {
        System.Collections.Generic.List<Collider> found = new System.Collections.Generic.List<Collider>();
        foreach (Collider c in FindObjectsOfType<Collider>())
            if (c.CompareTag("Claw"))
                found.Add(c);
        claws = found.ToArray();
        pandas = FindObjectsOfType<SmartGrabber>();
        bodies = FindObjectsOfType<ArticulationBody>();
    }

    private static string V(Vector3 p)
    {
        return string.Format(CultureInfo.InvariantCulture, "[{0:F4},{1:F4},{2:F4}]", p.x, p.y, p.z);
    }

    private void FixedUpdate()
    {
        if (writer == null || Time.time < next)
            return;
        next = Time.time + 0.1f;
        StringBuilder s = new StringBuilder();
        s.AppendFormat(CultureInfo.InvariantCulture, "{{\"t\":{0:F2},\"pandas\":{{", Time.time);
        for (int i = 0; i < pandas.Length; i++)
            s.Append(i > 0 ? "," : "").Append('"').Append(pandas[i].name).Append("\":[")
             .Append(pandas[i].isGrabbed ? "1," : "0,").Append(V(pandas[i].transform.position)).Append(']');
        s.Append("},\"bodies\":{");
        bool first = true;
        foreach (ArticulationBody b in bodies)
        {
            bool joint = b.jointType == ArticulationJointType.RevoluteJoint && b.jointPosition.dofCount > 0;
            if (!joint && b.name != "upper_blue_v1_1")
                continue;
            s.Append(first ? "" : ",").Append('"').Append(b.name).Append("\":[");
            s.AppendFormat(CultureInfo.InvariantCulture, "{0:F2},", joint ? b.jointPosition[0] * Mathf.Rad2Deg : 0f);
            s.Append(V(b.worldCenterOfMass)).Append(']');
            first = false;
        }
        s.Append("},\"claws\":[");
        for (int i = 0; i < claws.Length; i++)
        {
            Bounds b = claws[i].bounds;
            s.Append(i > 0 ? "," : "").Append('[').Append(V(b.min)).Append(',').Append(V(b.max)).Append(']');
        }
        writer.WriteLine(s.Append("]}"));
    }

    private void OnDestroy()
    {
        if (writer != null)
            writer.Close();
    }
}
