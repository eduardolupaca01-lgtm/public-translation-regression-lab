using System;
using System.Collections.Generic;
namespace UnityRA.Native
{
    public static class RejectionSummary
    {
        static readonly string[] Keys={"source_structure","quality","output_structure","surface","incomplete","model_error","model_shape","initialization"};
        static readonly string[] Labels={"estructura","calidad","salida","controles","incompleta","modelo","respuesta","inicio"};
        public static string Format(Dictionary<string,int> values)
        {
            if(values==null)return "";
            var parts=new List<string>();
            for(int i=0;i<Keys.Length;i++)
            {
                int n;if(values.TryGetValue(Keys[i],out n)&&n>0)parts.Add(Labels[i]+": "+n);
            }
            return string.Join(" | ",parts);
        }
    }
}
