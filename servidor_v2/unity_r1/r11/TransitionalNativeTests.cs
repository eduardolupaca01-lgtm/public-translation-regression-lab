// Native 2019/2020 owner fixtures. No simulation of an unavailable Unity SDK.
using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using Servidor.UnityR2;
using Servidor.UnityR9;

public class TransitionalNativeTests {
    [UnityTest] public IEnumerator TextMeshOriginalWorldControl(){
        var go=new GameObject("authored-world-text",typeof(TextMesh));
        try{
            var mesh=go.GetComponent<TextMesh>();mesh.font=Resources.GetBuiltinResource<Font>("Arial.ttf");
            Assert.IsNotNull(mesh.font);mesh.fontSize=30;mesh.characterSize=.2f;mesh.text="Open.";
            yield return null;
            var renderer=go.GetComponent<MeshRenderer>();Assert.IsNotNull(renderer);
            var surface=TextMeshViews.Bind(mesh,delegate(string candidate){
                foreach(char c in candidate)if(!Char.IsWhiteSpace(c)&&!mesh.font.HasCharacter(c))return false;
                // Fixture owner explicitly reserves space for the complete line.
                return candidate.Length<=80;
            },delegate(double progress){});
            var projection=new Projection(surface,TextContract.Valid);
            var ticket=projection.Begin("Open.",1);
            Assert.IsTrue(projection.Accept(ticket,"Abre la puerta principal."));
            yield return null;
            Assert.AreEqual("Abre la puerta principal.",mesh.text);
            Assert.Greater(renderer.bounds.size.x,0);
            Assert.AreEqual(1,go.GetComponents<TextMesh>().Length);
            Assert.IsTrue(projection.Restore());Assert.AreEqual("Open.",mesh.text);
        }finally{UnityEngine.Object.DestroyImmediate(go);}
    }
    [Test] public void ImguiOriginalContentAndIconPreserved(){
        var font=Resources.GetBuiltinResource<Font>("Arial.ttf");Assert.IsNotNull(font);
        var icon=new Texture2D(2,2);
        try{
            var original=new GUIContent("Open.",icon,"original-tooltip");
            var style=new GUIStyle();style.font=font;style.fontSize=20;style.wordWrap=true;
            GUIContent content;GUIStyle fitted;
            Assert.IsTrue(ImguiViews.TryLayout(original,style,new Rect(0,0,500,100),"Abre la puerta principal.",12,out content,out fitted));
            Assert.AreEqual("Abre la puerta principal.",content.text);
            Assert.AreSame(icon,content.image);Assert.AreEqual("original-tooltip",content.tooltip);
            Assert.AreEqual("Open.",original.text);Assert.AreEqual(20,style.fontSize);
        }finally{UnityEngine.Object.DestroyImmediate(icon);}
    }
}
