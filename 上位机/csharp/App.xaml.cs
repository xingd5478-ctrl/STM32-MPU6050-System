using System.Windows;
using Mpu6050Host.Cli;

namespace Mpu6050Host;

/// <summary>
/// 应用入口：带参数时进入命令行批处理模式，无参数时启动图形界面。
/// </summary>
public partial class App : Application
{
    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        if (e.Args.Length > 0)
        {
            Shutdown(CliRunner.Run(e.Args));
            return;
        }
        new MainWindow().Show();
    }
}
