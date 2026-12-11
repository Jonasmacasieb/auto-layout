
from pathlib import Path
import math
def q(v): return str(v).replace("\\","\\\\").replace("'","\\'").replace("\r"," ").replace("\n"," ")

def build_jsx(project,output):
    lines=["var oldUnits=app.preferences.rulerUnits;var oldDialogs=app.displayDialogs;"]
    if project.template_psd and Path(project.template_psd).exists():
        lines.append("var doc=app.open(new File('%s'));"%q(project.template_psd))
    else:
        lines.append("var doc;try{app.displayDialogs=DialogModes.NO;app.preferences.rulerUnits=Units.PIXELS;doc=app.documents.add(%d,%d,%d,'SHEZART JERSEY',NewDocumentMode.RGB,DocumentFill.TRANSPARENT);}finally{app.preferences.rulerUnits=oldUnits;app.displayDialogs=oldDialogs;}"%(project.width,project.height,project.dpi))
    lines += ["app.activeDocument=doc;app.preferences.rulerUnits=Units.PIXELS;",
              "function group(n){for(var i=0;i<doc.layerSets.length;i++){if(doc.layerSets[i].name==n)return doc.layerSets[i];}var g=doc.layerSets.add();g.name=n;return g;}",
              "function px(v){return UnitValue(v,'px');}"]
    names={"FRONT":"PANEL_FRONT","BACK":"PANEL_BACK","SLEEVES":"SLEEVES"}
    path_index=0
    for panel,gname in names.items():
        lines.append("var g_%s=group('%s');"%(panel,gname))
        for a in project.assets:
            if a.panel!=panel or not a.visible: continue
            if a.kind=="image":
                lines += ["var f=new File('%s');if(!f.exists){throw new Error('Missing image asset: '+f.fsName);}app.open(f);var sd=app.activeDocument;"%q(a.source),
                          "sd.activeLayer.duplicate(g_%s,ElementPlacement.PLACEATBEGINNING);sd.close(SaveOptions.DONOTSAVECHANGES);app.activeDocument=doc;"%panel,
                          "var l=g_%s.layers[0];l.name='%s';"%(panel,q(a.name)),
                          "var b=l.bounds,bw=b[2].as('px')-b[0].as('px'),bh=b[3].as('px')-b[1].as('px');",
                          "l.resize(bw?%s/bw*100:100,bh?%s/bh*100:100,AnchorPosition.TOPLEFT);"% (a.w,a.h),
                          "b=l.bounds;l.translate(px(%s-b[0].as('px')),px(%s-b[1].as('px')));"% (a.x,a.y)]
            else:
                lines.append("var t=g_%s.artLayers.add();t.kind=LayerKind.TEXT;t.name='%s';t.textItem.contents='%s';t.textItem.position=[px(%s),px(%s)];t.textItem.size=px(%s);t.textItem.color.rgb.hexValue='%s';"%
                             (panel,q(a.name),q(a.text),a.x,a.y+a.h,a.font_size,a.color.lstrip("#")))
            if a.vector_points:
                if len(a.vector_points)<3:
                    raise ValueError("Vector trace for %s must have at least three points."%a.name)
                point_array="trace_points_%d"%path_index
                point_var="trace_point_%d"%path_index
                subpath_var="trace_subpath_%d"%path_index
                lines.append("var %s=[];"%point_array)
                for point in a.vector_points:
                    if not isinstance(point,(list,tuple)) or len(point)!=2:
                        raise ValueError("Vector trace for %s contains an invalid point."%a.name)
                    x,y=float(point[0]),float(point[1])
                    if not math.isfinite(x) or not math.isfinite(y):
                        raise ValueError("Vector trace for %s contains non-finite coordinates."%a.name)
                    lines.append(
                        "var %s=new PathPointInfo();%s.kind=PointKind.CORNERPOINT;"
                        "%s.anchor=[%.6f,%.6f];%s.leftDirection=[%.6f,%.6f];"
                        "%s.rightDirection=[%.6f,%.6f];%s.push(%s);"
                        % (point_var,point_var,point_var,x,y,point_var,x,y,point_var,x,y,point_array,point_var)
                    )
                lines.append(
                    "var %s=new SubPathInfo();%s.closed=true;%s.operation=ShapeOperation.SHAPEADD;"
                    "%s.entireSubPath=%s;doc.pathItems.add('%s',[ %s ]);"
                    % (
                        subpath_var,
                        subpath_var,
                        subpath_var,
                        subpath_var,
                        point_array,
                        q("TRACE %03d - %s - %s"%(path_index+1,panel,a.name)),
                        subpath_var,
                    )
                )
                path_index+=1
    lines += ["app.preferences.rulerUnits=oldUnits;var out=new File('%s');var opts=new PhotoshopSaveOptions();opts.layers=true;doc.saveAs(out,opts,true,Extension.LOWERCASE);"%q(output)]
    return "\n".join(lines)
