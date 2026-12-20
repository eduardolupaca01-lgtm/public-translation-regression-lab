using System;
using System.Windows.Forms;
using System.Drawing;
using System.IO;
public class Consulta {
 [STAThread] public static void Main(){
   var dark=Directory.Exists("Data/BasicData");
   Form f=new Form{Text="DialogSample",StartPosition=FormStartPosition.CenterScreen,ClientSize=new Size(740,480),BackColor=Color.SkyBlue};
   f.Controls.Add(new Label{Left=26,Top=350,Width=688,Height=110,Text="Please open the door.",TextAlign=ContentAlignment.MiddleCenter,BackColor=dark?Color.DarkSlateBlue:Color.FloralWhite,ForeColor=dark?Color.White:Color.Black,Font=new Font(dark?"Consolas":"Arial",22)});
   f.Controls.Add(new Label{Left=35,Top=132,Width=204,Height=54,Text="Continue",TextAlign=ContentAlignment.MiddleCenter,BackColor=Color.White,ForeColor=Color.Black,Font=new Font("Arial",21)});
   f.Controls.Add(new Label{Left=35,Top=222,Width=204,Height=54,Text="Go back",TextAlign=ContentAlignment.MiddleCenter,BackColor=Color.White,ForeColor=Color.Black,Font=new Font("Arial",21)});
   f.Shown+=(s,e)=>{f.Activate();};
   Timer timer=new Timer{Interval=65000};timer.Tick+=(s,e)=>{f.Close();};timer.Start();
   Application.Run(f);
 }
}
