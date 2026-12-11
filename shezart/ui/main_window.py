
import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
import os
from pathlib import Path
import threading
from PIL import ImageTk
from shezart.models.project import Project,PANELS
from shezart.core.renderer import render_panel,export_png
from shezart.services.asset_service import inspect_image
from shezart.services.auto_layout_service import auto_layout_flat_artwork
from shezart.services.gemini_auto_layout_service import auto_layout_with_gemini
from shezart.integrations.photoshop.bridge import export_to_photoshop

BG="#101a29"; SIDE="#152235"; TXT="#e5edf7"; MUTED="#9aadc1"; BLUE="#2b6388"; GREEN="#176b55"
class Window:
 def __init__(self,root):
  self.root=root;root.title("SHEZART AI JERSEY AUTO LAYOUT");root.geometry("1500x900");root.minsize(1120,700);root.configure(bg=BG)
  self.project=Project();self.panel="FRONT";self.selected=None;self.drag=None;self.scale=1;self.photo=None
  self.build();self.refresh()
 def section(self,p,t):tk.Label(p,text=t,bg=p["bg"],fg="#83c3fa",font=("Arial",11,"bold")).pack(anchor="w",padx=15,pady=(16,7))
 def build(self):
  top=tk.Frame(self.root,bg="#111827",height=64);top.pack(fill="x")
  tk.Label(top,text="SHEZART",bg="#111827",fg="#75b9f5",font=("Arial",20,"bold")).pack(side="left",padx=(22,5),pady=14)
  tk.Label(top,text="AI JERSEY AUTO LAYOUT",bg="#111827",fg=TXT,font=("Arial",14,"bold")).pack(side="left")
  for t,c,col in [("NEW PROJECT",self.new,"#203b53"),("OPEN PROJECT",self.open,"#203b53"),("SAVE PROJECT",self.save,GREEN)]:
   tk.Button(top,text=t,command=c,bg=col,fg="white",relief="flat",padx=13,pady=9).pack(side="right",padx=7,pady=11)
  body=tk.Frame(self.root,bg=BG);body.pack(fill="both",expand=True,padx=13,pady=12)
  left=tk.Frame(body,bg=SIDE,width=245,highlightbackground="#344a61",highlightthickness=1);left.pack(side="left",fill="y",padx=(0,10));left.pack_propagate(False)
  center=tk.Frame(body,bg="#121e2e",highlightbackground="#344a61",highlightthickness=1);center.pack(side="left",fill="both",expand=True,padx=(0,10))
  right=tk.Frame(body,bg=SIDE,width=320,highlightbackground="#344a61",highlightthickness=1);right.pack(side="right",fill="y");right.pack_propagate(False)
  self.section(left,"WORKFLOW")
  for i,t in enumerate(["01  Reference & Template","02  Find & Extract","03  Layer Assets","04  Panel Mapping","05  Photoshop Export"]):
   tk.Button(left,text=t,anchor="w",command=lambda i=i:self.workflow(i),bg="#1b2b40",fg=TXT,relief="flat",padx=10,pady=10).pack(fill="x",padx=12,pady=3)
  content_box=ttk.LabelFrame(left,text="LAYER CONTENT")
  content_box.pack(fill="x",padx=10,pady=8)
  self.layer_content_mode=tk.StringVar(value="full_trace")
  for label,value in [
   ("Full layer trace (all objects/patterns)","full_trace"),
   ("Logos/design only (no text/numbers)","graphics_only"),
   ("Background only (no text/numbers/logos)","background_only"),
  ]:
   ttk.Radiobutton(
    content_box,
    text=label,
    variable=self.layer_content_mode,
    value=value
   ).pack(anchor="w",padx=5,pady=3)
  self.section(left,"PROJECT FILES")
  self.files=tk.Listbox(left,bg=SIDE,fg="#bdcada",relief="flat",highlightthickness=0,height=8);self.files.pack(fill="x",padx=14)
  for t,c,col in [("+ IMPORT REFERENCE GUIDE",self.import_reference,BLUE),("AUTO LAYOUT REFERENCE",self.auto_layout,GREEN),("CLEAR REFERENCE GUIDE",self.clear_reference,"#203b53"),("SET PSD TEMPLATE",self.template,"#203b53")]:
   button=tk.Button(left,text=t,command=c,bg=col,fg="white",relief="flat",pady=9)
   button.pack(fill="x",padx=12,pady=4)
   if t=="AUTO LAYOUT REFERENCE":self.auto_layout_button=button
  head=tk.Frame(center,bg="#121e2e");head.pack(fill="x",padx=20,pady=(16,5))
  tk.Label(head,text="JERSEY PANEL WORKSPACE",bg="#121e2e",fg=TXT,font=("Arial",15,"bold")).pack(anchor="w")
  self.canvas_info=tk.Label(head,text="",bg="#121e2e",fg=MUTED)
  self.canvas_info.pack(anchor="w",pady=4)
  tabs=tk.Frame(center,bg="#121e2e");tabs.pack(fill="x",padx=20)
  self.tabbuttons={}
  for p in PANELS:
   b=tk.Button(tabs,text=p,command=lambda p=p:self.set_panel(p),bg=BLUE if p==self.panel else "#1b2b40",fg=TXT,relief="flat",padx=20,pady=8);b.pack(side="left",padx=(0,7));self.tabbuttons[p]=b
  self.canvas=tk.Canvas(center,bg="#0e1826",highlightthickness=0);self.canvas.pack(fill="both",expand=True,padx=12,pady=10)
  self.canvas.bind("<Configure>",lambda e:self.render());self.canvas.bind("<Button-1>",self.down);self.canvas.bind("<B1-Motion>",self.move);self.canvas.bind("<ButtonRelease-1>",self.up)
  self.section(right,"LAYER ASSETS")
  tk.Label(right,text="Imported objects • editable placement fields",bg=SIDE,fg=MUTED).pack(anchor="w",padx=15,pady=(0,8))
  self.tree=ttk.Treeview(right,columns=("panel","type"),show="tree headings",height=8);self.tree.heading("#0",text="OBJECT");self.tree.heading("panel",text="PANEL");self.tree.heading("type",text="TYPE");self.tree.column("#0",width=135);self.tree.column("panel",width=65);self.tree.column("type",width=65);self.tree.pack(fill="x",padx=10);self.tree.bind("<<TreeviewSelect>>",self.choose)
  box=tk.LabelFrame(right,text="PLACEMENT",bg=SIDE,fg="#83c3fa",padx=8,pady=6);box.pack(fill="x",padx=10,pady=10)
  self.vars={}
  for label,k in [("X","x"),("Y","y"),("WIDTH","w"),("HEIGHT","h"),("ROTATION","rotation")]:
   r=tk.Frame(box,bg=SIDE);r.pack(fill="x",pady=2);tk.Label(r,text=label,width=10,anchor="w",bg=SIDE,fg=TXT).pack(side="left")
   v=tk.StringVar(value="0");self.vars[k]=v;tk.Entry(r,textvariable=v,bg="#20334a",fg="white",insertbackground="white",relief="flat").pack(side="left",fill="x",expand=True)
  r=tk.Frame(box,bg=SIDE);r.pack(fill="x",pady=3);tk.Label(r,text="PANEL",width=10,anchor="w",bg=SIDE,fg=TXT).pack(side="left")
  self.panelvar=tk.StringVar(value="FRONT");ttk.Combobox(r,textvariable=self.panelvar,values=PANELS,state="readonly").pack(side="left",fill="x",expand=True)
  tk.Button(box,text="APPLY PLACEMENT",command=self.apply,bg=BLUE,fg="white",relief="flat").pack(fill="x",pady=6)
  for t,c,col in [("DELETE SELECTED LAYER",self.delete,"#713e4c"),("CREATE LAYERED PSD IN PHOTOSHOP",self.psd,GREEN),("EXPORT ACTIVE PANEL PNG",self.png,BLUE)]:
   tk.Button(right,text=t,command=c,bg=col,fg="white",relief="flat",pady=8).pack(fill="x",padx=10,pady=3)
  self.section(right,"OUTPUT LAYERS")
  tk.Label(right,text="PANEL_FRONT / editable assets\\nPANEL_BACK / editable assets\\nSLEEVES / editable assets",bg=SIDE,fg="#bdcada",justify="left").pack(anchor="w",padx=17)
  self.status=tk.Label(self.root,text="Ready • offline OCR auto-layout draft available",bg="#0b1420",fg=MUTED,anchor="w",padx=12);self.status.pack(fill="x")
 def current(self):return next((a for a in self.project.assets if a.id==self.selected),None)
 def workflow(self,i):
  msg=["Start with NEW PROJECT and enter canvas width, height and DPI. Import a flat reference image before using AUTO LAYOUT REFERENCE.","Choose fully local image analysis to create a Photoshop PSD automatically, or opt in to Gemini online analysis. Online mode sends the reference image to Google Gemini; generated polygon layers need careful review.","Review and adjust the generated layer assets.","Switch panels or change an asset's target panel in Placement.","Offline layout creates its PSD automatically. Use CREATE LAYERED PSD IN PHOTOSHOP to export again or create a PSD from an online result."]
  messagebox.showinfo("Workflow",msg[i])
 def set_panel(self,p):
  self.panel=p
  for k,b in self.tabbuttons.items():b.configure(bg=BLUE if k==p else "#1b2b40")
  self.render()
 def refresh(self):
  self.canvas_info.configure(text="Canvas: %.2g x %.2g in @ %d DPI (%d x %d px)"%(self.project.width/self.project.dpi,self.project.height/self.project.dpi,self.project.dpi,self.project.width,self.project.height))
  self.files.delete(0,"end")
  if self.project.reference_image:self.files.insert("end","REFERENCE: "+Path(self.project.reference_image).name)
  if self.project.template_psd:self.files.insert("end","PSD: "+Path(self.project.template_psd).name)
  for a in self.project.assets:self.files.insert("end",a.kind.upper()+": "+a.name)
  for i in self.tree.get_children():self.tree.delete(i)
  for a in self.project.assets:self.tree.insert("","end",iid=a.id,text=a.name,values=(a.panel,(a.object_type or a.kind).upper()))
  if self.current():self.tree.selection_set(self.selected);self.load_fields()
  self.render()
 def template(self):
  p=filedialog.askopenfilename(filetypes=[("Photoshop PSD","*.psd")])
  if p:self.project.template_psd=str(Path(p).resolve());self.refresh()
 def import_reference(self):
  p=filedialog.askopenfilename(filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff")])
  if not p:return
  try:
   inspect_image(p)
   self.project.reference_image=str(Path(p).resolve())
   self.refresh()
  except (OSError,ValueError) as e:messagebox.showerror("Reference import failed",str(e))
 def auto_layout(self):
  if not self.project.reference_image:
   messagebox.showwarning("No reference","Import a flat, side-by-side FRONT/BACK artwork image first.")
   return
  online=messagebox.askyesnocancel(
   "Auto-layout mode",
   "Send this reference image to Google Gemini for online component detection?\n\n"
   "Yes: Gemini online (image is uploaded; API key and usage charges may apply)\n"
   "No: Offline local image analysis, then automatic Photoshop PSD export (no upload)\n"
   "Cancel: stop",
   parent=self.root,
   default=messagebox.NO
  )
  if online is None:return
  content_mode=self.layer_content_mode.get()
  api_key=None
  if online:
   api_key=(
    os.environ.get("GEMINI_API_KEY","").strip()
    or os.environ.get("GOOGLE_API_KEY","").strip()
   )
   if not api_key:
    api_key=simpledialog.askstring(
     "Gemini API key",
     "Enter your Google AI Studio API key. It is used for this request only and is not saved.",
     show="*",
     parent=self.root
    )
    if api_key is None:return
    api_key=api_key.strip()
   if not api_key:
    messagebox.showwarning("Gemini API key","A Google AI Studio API key is required for online auto-layout.",parent=self.root)
    return
  output_root=filedialog.askdirectory(
   title="Choose a folder for generated design layers",
   initialdir=str(Path(self.project.reference_image).parent)
  )
  if not output_root:return
  if online:
   reference_image=self.project.reference_image
   project=self.project
   canvas_width=self.project.width
   canvas_height=self.project.height
   self.auto_layout_button.configure(state="disabled")
   self.status.configure(text="Gemini online analysis is running...")
   self.root.update_idletasks()
   threading.Thread(
    target=self._run_ai_auto_layout,
     args=(reference_image,output_root,api_key,content_mode,canvas_width,canvas_height,project),
    daemon=True
   ).start()
   return
  try:
   result=auto_layout_flat_artwork(
    self.project.reference_image,
    output_root,
    self.project.width,
     self.project.height,
     content_mode=content_mode
   )
  except (OSError,ValueError,RuntimeError) as e:
   messagebox.showerror("Auto-layout failed",str(e));return
  self._finish_auto_layout(result,"Offline",auto_export_psd=True)
 def _run_ai_auto_layout(self,reference_image,output_root,api_key,content_mode,canvas_width,canvas_height,project):
  try:
   result=auto_layout_with_gemini(
    reference_image,
    output_root,
    canvas_width,
    canvas_height,
    api_key,
    content_mode=content_mode
   )
  except Exception as e:
   api_error=e
   try:
    result=auto_layout_flat_artwork(
     reference_image,
     output_root,
     canvas_width,
     canvas_height,
     content_mode=content_mode
    )
    offline_error=None
   except Exception as fallback_error:
    result=None
    offline_error=fallback_error
  else:
   api_error=None
   offline_error=None
  self.root.after(
   0,
   self._finish_ai_auto_layout,
   result,
   api_error,
   offline_error,
   project
  )
 def _finish_ai_auto_layout(self,result,api_error,offline_error,project):
  self.auto_layout_button.configure(state="normal")
  if offline_error:
   self.status.configure(text="Gemini and offline auto-layout failed.")
   messagebox.showerror(
    "Auto-layout failed",
    "Gemini analysis failed: "+str(api_error)+"\n\n"
    "Offline fallback failed: "+str(offline_error),
    parent=self.root
   )
   return
  if self.project is not project:
   completed_by="Gemini" if api_error is None else "Offline fallback"
   self.status.configure(text=completed_by+" output saved but not added: the active project changed.")
   messagebox.showwarning(
    "Project changed",
    completed_by+" finished, but the active project changed while analysis was running. "
    "Generated files remain in "+str(result.output_dir)+".",
    parent=self.root
   )
   return
  if api_error:
   error_summary=str(api_error)
   if len(error_summary)>160:error_summary=error_summary[:157]+"..."
   self._finish_auto_layout(
    result,
    "Offline fallback",
    auto_export_psd=True,
    status_note="Gemini failed ("+error_summary+"); local fallback was used.",
    show_completion=False
   )
   return
  self._finish_auto_layout(result,"Gemini online")
 def _finish_auto_layout(
  self,
  result,
  mode,
  auto_export_psd=False,
  status_note=None,
  show_completion=True
 ):
  source_stem=Path(self.project.reference_image).stem if self.project.reference_image else "shezart"
  self.project.assets.extend(result.assets)
  self.project.reference_image=""
  self.selected=result.assets[0].id if result.assets else None
  trace_count=sum(1 for asset in result.assets if len(asset.vector_points)>=3)
  self.set_panel("FRONT")
  self.refresh()
  details=[
   "Created %d raster layers and %d vector paths in %s."%(len(result.assets),trace_count,result.output_dir),
   "Check each FRONT/BACK layer for segmentation and cleanup errors."
  ]
  if auto_export_psd:
   psd_output=result.output_dir/(source_stem+"_layout.psd")
   suffix=2
   while psd_output.exists():
    psd_output=result.output_dir/(source_stem+"_layout_"+str(suffix)+".psd")
    suffix+=1
   try:
    export_to_photoshop(self.project,str(psd_output))
   except Exception as error:
    self.status.configure(text=(status_note+" " if status_note else "")+"Offline layout created; Photoshop PSD export failed.")
    details.extend([
     "Automatic Photoshop export failed: "+str(error),
     "Your generated layers remain in the project; use CREATE LAYERED PSD IN PHOTOSHOP to retry."
    ])
    if result.warnings:details.extend(result.warnings)
    messagebox.showwarning(
     "Offline layout ready; PSD export failed",
     "\n\n".join(details),
     parent=self.root
    )
    return
   self.status.configure(text=(status_note+" " if status_note else "")+"Offline layout and Photoshop PSD created: "+str(psd_output))
   details.insert(1,"Layered PSD saved to "+str(psd_output)+".")
   details.append("The PSD contains editable panel groups and detected text/logo layers; other panel artwork remains merged.")
  else:
   self.status.configure(text=(status_note+" " if status_note else "")+mode+" auto-layout draft created: "+str(len(result.assets))+" raster layers and "+str(trace_count)+" vector paths")
   details.append("Use CREATE LAYERED PSD IN PHOTOSHOP to export the project.")
  if trace_count:
   details.append("Open the Paths panel in Photoshop to review or edit the vector traces.")
  if result.warnings:details.extend(result.warnings)
  title="Offline layout and Photoshop export complete" if auto_export_psd else mode+" auto-layout draft complete"
  if show_completion:
   messagebox.showinfo(title,"\n\n".join(details),parent=self.root)
 def clear_reference(self):
  self.project.reference_image=""
  self.refresh()
 def choose(self,_=None):
  sel=self.tree.selection()
  if sel:
   self.selected=sel[0];a=self.current()
   if a:self.set_panel(a.panel);self.load_fields()
 def load_fields(self):
  a=self.current()
  if a:
   for k,v in self.vars.items():v.set(str(getattr(a,k)))
   self.panelvar.set(a.panel)
 def apply(self):
  a=self.current()
  if not a:return
  try:
   for k,v in self.vars.items():setattr(a,k,float(v.get()))
   if a.w<=0 or a.h<=0:raise ValueError("Width and height must be positive.")
   a.panel=self.panelvar.get();self.set_panel(a.panel);self.refresh()
  except Exception as e:messagebox.showerror("Placement error",str(e))
 def delete(self):
  if self.selected:self.project.assets=[a for a in self.project.assets if a.id!=self.selected];self.selected=None;self.refresh()
 def render(self):
  if not hasattr(self,"canvas"):return
  cw=max(100,self.canvas.winfo_width()-30);ch=max(100,self.canvas.winfo_height()-35);self.scale=min(cw/self.project.width,ch/self.project.height)
  w=max(1,int(self.project.width*self.scale));h=max(1,int(self.project.height*self.scale));self.canvas.delete("all")
  im=render_panel(self.project,self.panel,size=(w,h),reference=self.project.reference_image);self.photo=ImageTk.PhotoImage(im)
  ox=(self.canvas.winfo_width()-w)//2;oy=(self.canvas.winfo_height()-h)//2;self.origin=(ox,oy);self.canvas.create_image(ox,oy,image=self.photo,anchor="nw")
  a=self.current()
  if a and a.panel==self.panel:self.canvas.create_rectangle(ox+a.x*self.scale,oy+a.y*self.scale,ox+(a.x+a.w)*self.scale,oy+(a.y+a.h)*self.scale,outline="#ffc45e",width=2,dash=(5,3))
 def down(self,e):
  ox,oy=self.origin;px=(e.x-ox)/self.scale;py=(e.y-oy)/self.scale
  hits=[a for a in self.project.assets if a.panel==self.panel and a.visible and a.x<=px<=a.x+a.w and a.y<=py<=a.y+a.h]
  if hits:
   a=hits[-1];self.selected=a.id;self.drag=(px-a.x,py-a.y);self.tree.selection_set(a.id);self.load_fields();self.render()
 def move(self,e):
  a=self.current()
  if not a or not self.drag:return
  ox,oy=self.origin;a.x=max(0,min(self.project.width-a.w,(e.x-ox)/self.scale-self.drag[0]));a.y=max(0,min(self.project.height-a.h,(e.y-oy)/self.scale-self.drag[1]));self.load_fields();self.render()
 def up(self,e):self.drag=None
 def save(self):
  p=filedialog.asksaveasfilename(defaultextension=".shezart.json",filetypes=[("SHEZART project","*.shezart.json")])
  if p:
   try:self.project.save(p);self.status.configure(text="Saved: "+p)
   except Exception as e:messagebox.showerror("Save failed",str(e))
 def open(self):
  p=filedialog.askopenfilename(filetypes=[("SHEZART project","*.json")])
  if p:
   try:self.project=Project.load(p);self.selected=None;self.panel="FRONT";self.refresh()
   except Exception as e:messagebox.showerror("Open failed",str(e))
 def new(self):
  if self.project.assets and not messagebox.askyesno("New project","Discard current unsaved project?"):return
  values=simpledialog.askstring("New document","Width, height, resolution (inches, inches, DPI):",initialvalue="20, 20, 150",parent=self.root)
  if values is None:return
  try:
   parts=[float(value.strip()) for value in values.split(",")]
   if len(parts)!=3:raise ValueError("Enter three values separated by commas, such as 20, 20, 150.")
   width_inches,height_inches,dpi=parts
   self.project=Project.from_inches(width_inches,height_inches,dpi)
  except ValueError as e:
   messagebox.showerror("New document",str(e),parent=self.root);return
  self.selected=None;self.panel="FRONT";self.refresh()
 def png(self):
  p=filedialog.asksaveasfilename(defaultextension=".png",filetypes=[("PNG","*.png")])
  if p:
   try:export_png(self.project,self.panel,p);messagebox.showinfo("Export complete",p)
   except Exception as e:messagebox.showerror("Export failed",str(e))
 def psd(self):
  if not self.project.assets:messagebox.showwarning("No assets","Add assets before PSD export.");return
  p=filedialog.asksaveasfilename(defaultextension=".psd",filetypes=[("Photoshop PSD","*.psd")])
  if p:
   try:export_to_photoshop(self.project,p);messagebox.showinfo("Photoshop","Script sent to Photoshop. Verify groups, masks and positions.")
   except Exception as e:messagebox.showerror("Photoshop export",str(e))
def launch():
 root=tk.Tk()
 try:
  st=ttk.Style();st.theme_use("clam");st.configure("Treeview",background="#1d2d42",foreground="#e5edf7",fieldbackground="#1d2d42",rowheight=28);st.configure("Treeview.Heading",background="#29425d",foreground="#e5edf7")
 except Exception:pass
 Window(root);root.mainloop()
