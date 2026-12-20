using System;
using System.Windows.Forms;
using System.Drawing;
using System.IO;
public class Consulta {
 [STAThread] public static void Main(){
   var dark=Directory.Exists("Data/BasicData");
   Form f=new Form{Text="DialogSample",StartPosition=FormStartPosition.CenterScreen,ClientSize=new Size(740,480),BackColor=Color.SkyBlue};
   f.Controls.Add(new Label{Left=26,Top=350,Width=688,Height=110,Text="Please open the door.",TextAlign=ContentAlignment.MiddleCenter,BackColor=dark?Color.DarkSlateBlue:Color.FloralWhite,ForeColor=dark?Color.White:Color.Black,Font=new Font(dark?"Consolas":"Arial",22)});
   f.Shown+=(s,e)=>{f.Activate();};
   Timer timer=new Timer{Interval=65000};timer.Tick+=(s,e)=>{f.Close();};timer.Start();
   Application.Run(f);
 }
}
