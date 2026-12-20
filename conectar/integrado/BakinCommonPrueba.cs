// Contrato neutral, independiente del código y los contenidos de juegos.
using System.Collections.Generic;
namespace Yukar.Common {
 public class Catalog {
  public static bool isLoading;
  public List<Rom.Script> items=new List<Rom.Script>();
  public Rom.LayoutProperties layouts=new Rom.LayoutProperties();
  public List<Rom.Cast> casts=new List<Rom.Cast>();
  public Rom.GameSettings settings=new Rom.GameSettings();
  public List<T> getFilteredItemList<T>() {
    var result=new List<T>();
    if(typeof(T)==typeof(Rom.Script))foreach(object x in items)result.Add((T)x);
    if(typeof(T)==typeof(Rom.Cast))foreach(object x in casts)result.Add((T)x);
    if(typeof(T)==typeof(Rom.LayoutProperties))result.Add((T)(object)layouts);
    return result;
  }
  public Rom.GameSettings getGameSettings(bool inCreateForce){return settings;}
  public List<T> getFilteredItemList<T>(List<T> items) {return items;}
 }
}
namespace Yukar.Common.Rom {
 public class Cast {public string description,name;public Cast(string n,string d){name=n;description=d;}}
 public class MenuSettings {
  public class MenuItem {
   public string text,name,actionTargetVariable;
   public List<MenuItem> subItems=new List<MenuItem>();
   public MenuItem(string t,string key){text=t;name=key;actionTargetVariable=key;}
  }
  public List<MenuItem> items=new List<MenuItem>();
 }
 public class LayoutProperties {
  public class LayoutNode {public MenuSettings MenuSettings{get;set;} public LayoutNode(){MenuSettings=new MenuSettings();}}
  public List<LayoutNode> AllLayoutNodes{get;set;}
  public LayoutProperties(){AllLayoutNodes=new List<LayoutNode>();}
 }
 public class GameSettings {
  public class Glossary {public string askExitGame="Do you really want to quit the game?"; public string yes="Yes";public string no="No";public string unknownControl="CONTROL_KEEP";}
  public Glossary glossary=new Glossary();
 }
 public class Script {
  public const string CANCEL_BRANCH_NAME="CANCEL_BRANCH";
  public class Attr {public virtual int GetInt(){return 0;}}
  public class StringAttr:Attr {public string value;public StringAttr(string s){value=s;}}
  public class IntAttr:Attr {public int value;public override int GetInt(){return value;}}
  public class Command {
   public enum FuncType {MESSAGE,DIALOGUE,CHOICES,TELOP,SPTEXT,OTHER}
   public FuncType type;public List<Attr> attrList=new List<Attr>();
   public Command(FuncType t,params Attr[] a){type=t;attrList.AddRange(a);}
  }
  public List<Command> commands=new List<Command>();
 }
}
