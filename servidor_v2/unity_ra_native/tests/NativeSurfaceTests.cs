using System;
using System.Linq;
using UnityRA.Native;
using UnityEngine;
using UnityEngine.UI;
using TMPro;
#if !RA_IL2CPP
using UnityEngine.UIElements;
#endif
static class NativeSurfaceTests
{
    static void Need(bool b,string m){if(!b)throw new Exception(m);}
    static GameObject Obj(int n){var g=new GameObject();g.transform.sibling=n;return g;}
    public static void Run()
    {
        UnityEngine.Object.All.Clear();
        var u=Obj(1).Add<Text>();u.text="Start";
        var tmp=Obj(2).Add<TMP_Text>();tmp.text="Continue";
        var meshObj=Obj(3);meshObj.Add<Renderer>();var mesh=meshObj.Add<TextMesh>();mesh.text="Exit";
        var parent=Obj(4);var input=parent.Add<InputField>();
        var child=Obj(0);child.transform.parent=parent.transform;var privateText=child.Add<Text>();privateText.text="Player";
        var external=Obj(5).Add<Text>();external.text="Secret";input.textComponent=external;
        var inputTmp=Obj(6).Add<TMP_InputField>();var tmpField=Obj(7).Add<TMP_Text>();tmpField.text="Password";inputTmp.textComponent=tmpField;
        var user=Obj(8);user.transform.name="player_name";var name=user.Add<Text>();name.text="Alice";
        var b=new FakeBridge{StartupReleased=true};var p=new Presentation(b,()=>30,"en");
#if !RA_IL2CPP
        var ng=Obj(9).Add<UILabel>();ng.text="Options";
        var ngParent=Obj(10);ngParent.Add<UIInput>();var ngChild=Obj(0);ngChild.transform.parent=ngParent.transform;var ngPrivate=ngChild.Add<UILabel>();ngPrivate.text="Private";
        var doc=Obj(11).Add<UIDocument>();var label=new Label{text="Help"};var button=new UnityEngine.UIElements.Button{text="Back"};doc.rootVisualElement.Add(label);doc.rootVisualElement.Add(button);
        var field=new TextField();var privateLabel=new Label{text="Email"};field.Add(privateLabel);doc.rootVisualElement.Add(field);
#endif
        var scanner=new SurfaceScanner();
        foreach(var s in scanner.Scan())p.Observe(s);
        var texts=b.Requests.Values.Select(v=>v.Text).ToArray();
        Need(texts.Contains("Start")&&texts.Contains("Continue")&&texts.Contains("Exit"),"native types captured");
        Need(!texts.Contains("Player")&&!texts.Contains("Secret")&&!texts.Contains("Password")&&!texts.Contains("Alice"),"input or name captured");
#if !RA_IL2CPP
        Need(texts.Contains("Options")&&texts.Contains("Help")&&texts.Contains("Back"),"optional Mono surfaces");
        Need(!texts.Contains("Private")&&!texts.Contains("Email"),"optional field captured");
#endif
        foreach(var request in b.Requests.Values)
            b.Ready(request,request.Text=="Start"?"Iniciar":request.Text=="Continue"?"Continuar":request.Text=="Exit"?"Salir":request.Text=="Options"?"Opciones":request.Text=="Help"?"Ayuda":"Volver");
        foreach(var s in scanner.Scan())p.Observe(s);
        Need(u.text=="Iniciar"&&tmp.text=="Continuar"&&mesh.text=="Salir","original native property");
        Need(privateText.text=="Player"&&external.text=="Secret"&&tmpField.text=="Password"&&name.text=="Alice","private changed");
#if !RA_IL2CPP
        Need(ng.text=="Opciones"&&label.text=="Ayuda"&&button.text=="Volver","optional native property");
#endif
        p.RestoreAll();Need(u.text=="Start"&&tmp.text=="Continue"&&mesh.text=="Exit","restoration");
        var blocked=Obj(12).Add<Text>();blocked.text="Hello";blocked.font.Allow=false;
        foreach(var s in scanner.Scan())p.Observe(s);
        foreach(var request in b.Requests.Values)if(request.Text=="Hello")b.Ready(request,"Hola");
        foreach(var s in scanner.Scan())p.Observe(s);
        Need(blocked.text=="Hello"&&p.FontRejected>0,"missing glyph");
        Console.WriteLine("UNITY_RA05_NATIVE_API_SHIM_PASS");
    }
}
