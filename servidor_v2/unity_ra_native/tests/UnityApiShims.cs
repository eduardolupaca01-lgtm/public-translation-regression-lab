// Synthetic API shape and state harness. These types are NOT Unity or BepInEx.
// Never copy these assemblies into an adapter archive.
using System;
using System.Collections.Generic;
using System.Linq;
namespace UnityEngine
{
    public class Object
    {
        static int next;readonly int id=++next;
        public static readonly List<Object> All=new List<Object>();
        public Object(){All.Add(this);}
        public int GetInstanceID(){return id;}
        public static T[] FindObjectsOfType<T>() where T:Object{return All.OfType<T>().ToArray();}
        public static Object[] FindObjectsOfType(Type t){return All.Where(t.IsInstanceOfType).ToArray();}
    }
    public static class Resources{public static Object[] FindObjectsOfTypeAll(Type t){return Object.FindObjectsOfType(t);}}
    public struct Scene{public string path,name;public int buildIndex;}
    public class GameObject:Object
    {
        public bool activeInHierarchy=true;public Scene scene=new Scene{path="Assets/Scene.unity",name="Scene",buildIndex=1};
        public readonly List<Component> components=new List<Component>();
        public Transform transform;
        public GameObject(){transform=new Transform{gameObject=this};components.Add(transform);}
        public T Add<T>() where T:Component,new(){var c=new T{gameObject=this};components.Add(c);return c;}
    }
    public class Component:Object
    {
        public GameObject gameObject;
        public Transform transform{get{return gameObject.transform;}}
        public T GetComponent<T>() where T:Component{return gameObject.components.OfType<T>().FirstOrDefault();}
        public T[] GetComponents<T>() where T:Component{return gameObject.components.OfType<T>().ToArray();}
        public Component[] GetComponents(Type t){return gameObject.components.Where(t.IsInstanceOfType).ToArray();}
        public T GetComponentInParent<T>() where T:Component{return (T)GetComponentInParent(typeof(T));}
        public Component GetComponentInParent(Type t)
        {for(var a=transform;a!=null;a=a.parent){var c=a.gameObject.components.FirstOrDefault(t.IsInstanceOfType);if(c!=null)return c;}return null;}
    }
    public class Transform:Component{public Transform parent;public string name="object";public int sibling;public int GetSiblingIndex(){return sibling;}}
    public class Behaviour:Component{public bool isActiveAndEnabled=true;}
    public class MonoBehaviour:Behaviour{public MonoBehaviour(){}public MonoBehaviour(IntPtr p){}}
    public class Renderer:Component{public bool enabled=true;}
    public class Font:Object{public bool Allow=true;public bool HasCharacter(char c){return Allow;}}
    public class TextMesh:Component{public string text;public Font font=new Font();}
    public enum KeyCode{F10}
    public static class Input{public static bool GetKeyDown(KeyCode key){return false;}}
}
namespace UnityEngine.UI
{
    public class Graphic:UnityEngine.Behaviour{}
    public class Button:UnityEngine.Behaviour{}
    public class Text:Graphic{public string text{get;set;} public UnityEngine.Font font{get;set;}=new UnityEngine.Font();}
    public class InputField:UnityEngine.Behaviour{public Text textComponent{get;set;} public Graphic placeholder{get;set;}}
}
namespace TMPro
{
    public class TMP_FontAsset:UnityEngine.Object{public bool Allow=true;public bool HasCharacter(int c){return Allow;}}
    public class TMP_Text:UnityEngine.UI.Graphic{public string text{get;set;} public TMP_FontAsset font{get;set;}=new TMP_FontAsset();}
    public class TMP_InputField:UnityEngine.Behaviour{public TMP_Text textComponent{get;set;} public UnityEngine.UI.Graphic placeholder{get;set;}}
}
namespace UnityEngine.UIElements
{
    public enum DisplayStyle{Flex,None}
    public struct ResolvedStyle{public DisplayStyle display;public UnityEngine.Font unityFont;}
    public class VisualElement
    {
        public string name="";public bool visible=true;public object panel=new object();
        public VisualElement parent;
        readonly List<VisualElement> children=new List<VisualElement>();
        public ResolvedStyle resolvedStyle=new ResolvedStyle{display=DisplayStyle.Flex,unityFont=new UnityEngine.Font()};
        public int childCount{get{return children.Count;}}
        public VisualElement ElementAt(int i){return children[i];}
        public int IndexOf(VisualElement e){return children.IndexOf(e);}
        public void Remove(VisualElement e){if(children.Remove(e))e.parent=null;}
        public void Add(VisualElement e){children.Add(e);e.parent=this;}
    }
    public class TextElement:VisualElement{public string text;}
    public class Label:TextElement{}
    public class Button:TextElement{}
    public class TextField:VisualElement{}
    public class UIDocument:UnityEngine.MonoBehaviour{public VisualElement rootVisualElement=new VisualElement();}
}
namespace BepInEx
{
    [AttributeUsage(AttributeTargets.Class)]public sealed class BepInPlugin:Attribute{public BepInPlugin(string id,string name,string version){}}
    public class Log{public void LogInfo(object value){}public void LogWarning(object value){}}
    public class ConfigEntry<T>{public T Value;}
    public class Configuration{public ConfigEntry<T> Bind<T>(string section,string key,T value,string description){return new ConfigEntry<T>{Value=value};}}
    public class BaseUnityPlugin:UnityEngine.MonoBehaviour{public readonly Log Logger=new Log();public readonly Configuration Config=new Configuration();}
}
namespace BepInEx.Unity.IL2CPP
{
    public abstract class BasePlugin
    {
        public readonly BepInEx.Log Log=new BepInEx.Log();public readonly BepInEx.Configuration Config=new BepInEx.Configuration();
        public abstract void Load();
        public T AddComponent<T>() where T:UnityEngine.MonoBehaviour{return (T)Activator.CreateInstance(typeof(T),IntPtr.Zero);}
    }
}
public class UILabel:UnityEngine.MonoBehaviour{public string text{get;set;}public UnityEngine.Font trueTypeFont{get;set;}=new UnityEngine.Font();}
public class UIInput:UnityEngine.MonoBehaviour{}

namespace Il2CppInterop.Runtime.Attributes { [AttributeUsage(AttributeTargets.Method)] public sealed class HideFromIl2CppAttribute:Attribute{} }
