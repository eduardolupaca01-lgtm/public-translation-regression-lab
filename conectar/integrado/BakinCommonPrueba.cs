// Contrato neutral, independiente del código y los contenidos de juegos.
using System.Collections.Generic;
namespace Yukar.Common {
 public class Catalog {
  public static bool isLoading;
  public List<Rom.Script> items=new List<Rom.Script>();
  public List<Rom.Script> getFilteredItemList<T>() {return items;}
  public List<T> getFilteredItemList<T>(List<T> items) {return items;}
 }
}
namespace Yukar.Common.Rom {
 public class Script {
  public const string CANCEL_BRANCH_NAME="CANCEL_BRANCH";
  public class Attr {public virtual int GetInt(){return 0;}}
  public class StringAttr:Attr {public string value;public StringAttr(string s){value=s;}}
  public class IntAttr:Attr {public int value;public override int GetInt(){return value;}}
  public class Command {
   public enum FuncType {MESSAGE,DIALOGUE,CHOICES,OTHER}
   public FuncType type;public List<Attr> attrList=new List<Attr>();
   public Command(FuncType t,params Attr[] a){type=t;attrList.AddRange(a);}
  }
  public List<Command> commands=new List<Command>();
 }
}
