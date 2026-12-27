"""Integration with a real QGIS application, not mocked PyQGIS."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import sys
import unittest
from qgis.core import (QgsApplication, QgsVectorLayer, QgsFeature, QgsGeometry, QgsPointXY,
                       QgsProcessingContext, QgsProcessingFeedback, QgsProject,
                       QgsProcessingUtils, QgsProcessingException, QgsGraduatedSymbolRenderer,
                       QgsProcessingOutputLayerDefinition, QgsStyle, QgsLayerTreeModel, QgsSingleSymbolRenderer,
                       QgsProcessing)
from igeat_ulb.provider import GravitRProvider

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], False)
app.initQgis()
sys.path.append("/usr/share/qgis/python/plugins")
import processing
from processing.core.Processing import Processing
Processing.initialize()
provider = GravitRProvider()
assert app.processingRegistry().addProvider(provider)


def layer(name, points):
    v=QgsVectorLayer("Point?crs=EPSG:31370&field=id:string&field=w:double",name,"memory")
    assert v.isValid()
    rows=[]
    for ident, weight, x,y in points:
        f=QgsFeature(v.fields())
        f.setAttributes([ident,weight])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x,y)))
        rows.append(f)
    assert v.dataProvider().addFeatures(rows)[0]
    return v


class Integration(unittest.TestCase):
    def test_run(self):
        supply=layer("s", [("s1",20,150000,170000),("s2",40,151000,170000),("s0",0,151000,170000)])
        demand=layer("d", [("d1",40,150100,170000),("d2",20,151100,170000)])
        context = QgsProcessingContext()
        context.setProject(QgsProject.instance())
        feedback=QgsProcessingFeedback()
        outputs=processing.run("igeat_ulb:allocation",{
            "SUPPLY":supply,"DEMAND":demand,"SUPPLY_FIELD":"w","DEMAND_FIELD":"w",
            "SUPPLY_ID":"id","DEMAND_ID":"id","CRS":"EPSG:31370",
            "OUT_DEMAND":"memory:","OUT_SUPPLY":"memory:","OUT_FLOWS":"memory:"
        }, context=context, feedback=feedback)
        print(feedback.textLog())
        self.assertEqual(outputs["CONVERGED"],"oui")
        self.assertEqual(outputs["OUT_DEMAND"].featureCount(),2)
        self.assertEqual(outputs["OUT_SUPPLY"].featureCount(),3)
        self.assertEqual(outputs["OUT_FLOWS"].featureCount(),4)
        scores = {f["gr_id"]:f for f in outputs["OUT_SUPPLY"].getFeatures()}
        self.assertAlmostEqual(scores["s1"]["gr_flow"],20,places=3)
        self.assertEqual(scores["s0"]["gr_flow"],0)
        self.assertIn("gr_mean_m", outputs["OUT_DEMAND"].fields().names())
        self.check_style(outputs["OUT_DEMAND"])
        self.check_supply_style(outputs["OUT_SUPPLY"])

    def check_style(self, layer, weight="gr_target", distance="gr_mean_m"):
        renderer = layer.renderer()
        self.assertIsInstance(renderer, QgsGraduatedSymbolRenderer)
        self.assertEqual(renderer.classAttribute(), distance)
        self.assertTrue(renderer.orderByEnabled())
        ranges = renderer.ranges()
        self.assertGreaterEqual(len(ranges),1)
        self.assertLessEqual(len(ranges),5)
        ramp = QgsStyle.defaultStyle().colorRamp("Viridis")
        for i, ran in enumerate(ranges):
            self.assertEqual(ran.symbol().color().name(),ramp.color(1-i/(len(ranges)-1) if len(ranges)>1 else .5).name())
            prop = ran.symbol().dataDefinedSize()
            self.assertEqual(prop.field(), weight)
            transformer=prop.transformer()
            # Exact area proportionality: quarter weight => half diameter.
            self.assertAlmostEqual(transformer.size(transformer.maxValue()/4),4.5)
            self.assertAlmostEqual(transformer.size(transformer.maxValue()),9)
            self.assertAlmostEqual(transformer.size(0),0)
        legend=renderer.dataDefinedSizeLegend()
        self.assertIsNotNone(legend)
        self.assertEqual(legend.title(),"Demande — quantité")
        self.assertGreaterEqual(len(legend.classes()),1)
        items=renderer.legendSymbolItems()
        self.assertEqual(items[0].label(),"Demande — quantité")
        print("LEGEND:", [i.label() for i in items])

    def check_supply_style(self, layer, weight="gr_target"):
        from igeat_ulb.symbology import SUPPLY_COLOR, SUPPLY_DIAMETER_MM
        renderer=layer.renderer()
        self.assertIsInstance(renderer,QgsSingleSymbolRenderer)
        self.assertEqual(renderer.symbol().color().name(),SUPPLY_COLOR)
        prop=renderer.symbol().dataDefinedSize()
        self.assertEqual(prop.field(),weight)
        transformer=prop.transformer()
        self.assertAlmostEqual(transformer.size(transformer.maxValue()/4),SUPPLY_DIAMETER_MM/2)
        self.assertAlmostEqual(transformer.size(transformer.maxValue()),SUPPLY_DIAMETER_MM)
        self.assertAlmostEqual(transformer.size(0),0)
        self.assertEqual(renderer.dataDefinedSizeLegend().title(),"Offre — capacité du modèle")
        print("SUPPLY LEGEND:", [i.label() for i in renderer.legendSymbolItems()])

    def test_group_full_results_and_repeated_runs(self):
        from processing.gui.Postprocessing import handleAlgorithmResults
        project=QgsProject.instance()
        root=project.layerTreeRoot()
        root.removeAllChildren()
        supply=layer("base offre",[("a",30,150000,170000)])
        demand=layer("base demande",[("a",10,150000,170000),("b",20,151000,170000)])
        base=root.insertGroup(0,"Données de base")
        for l in (supply,demand):
            project.addMapLayer(l,False)
            base.addLayer(l)
        for group_name in ("Résultats GravitR","Résultats GravitR (2)"):
            context=QgsProcessingContext()
            context.setProject(project)
            feedback=QgsProcessingFeedback()
            alg=app.processingRegistry().createAlgorithmById("igeat_ulb:allocation")
            params={"SUPPLY":supply,"DEMAND":demand,"SUPPLY_FIELD":"w","DEMAND_FIELD":"w",
                    **{k:QgsProcessingOutputLayerDefinition(QgsProcessing.TEMPORARY_OUTPUT,project)
                       for k in ("OUT_DEMAND","OUT_SUPPLY","OUT_FLOWS")}}
            outputs,ok=alg.run(params,context,feedback)
            self.assertTrue(ok)
            for role in ("OUT_DEMAND","OUT_SUPPLY","OUT_FLOWS"):
                self.assertEqual(context.layerToLoadOnCompletionDetails(outputs[role]).groupName,group_name)
            handleAlgorithmResults(alg,context,feedback,params)
            results=root.findGroup(group_name)
            self.assertIsNotNone(results)
            self.assertEqual([node.layerId() for node in results.children()],
                             [outputs["OUT_SUPPLY"],outputs["OUT_DEMAND"],outputs["OUT_FLOWS"]])
            self.assertEqual(root.children()[0].name(),group_name)
            self.assertEqual([node.layerId() for node in base.children()],[supply.id(),demand.id()])
            self.check_supply_style(project.mapLayer(outputs["OUT_SUPPLY"]))
            self.check_style(project.mapLayer(outputs["OUT_DEMAND"]))
            table=project.mapLayer(outputs["OUT_FLOWS"])
            self.assertEqual(table.featureCount(),2)
            self.assertFalse(table.isSpatial())
            self.assertEqual(table.providerType(),"memory")
            print("GROUP:",group_name,[node.name() for node in results.children()])
        project.clear()

    def test_project_output_postprocessor(self):
        import gc
        from processing.gui.Postprocessing import handleAlgorithmResults
        project=QgsProject.instance()
        supply=layer("s",[("a",30,150000,170000)])
        demand=layer("d",[("a",10,150000,170000),("b",20,151000,170000)])
        context=QgsProcessingContext()
        context.setProject(project)
        feedback=QgsProcessingFeedback()
        alg=app.processingRegistry().createAlgorithmById("igeat_ulb:allocation")
        params={"SUPPLY":supply,"DEMAND":demand,"SUPPLY_FIELD":"w","DEMAND_FIELD":"w",
                "OUT_DEMAND":QgsProcessingOutputLayerDefinition("memory:",project),
                "OUT_SUPPLY":"memory:"}
        outputs, ok=alg.run(params,context,feedback)
        self.assertTrue(ok)
        self.assertTrue(context.willLoadLayerOnCompletion(outputs["OUT_DEMAND"]))
        del alg
        gc.collect()
        alg=app.processingRegistry().createAlgorithmById("igeat_ulb:allocation")
        handleAlgorithmResults(alg,context,feedback,params)
        output=project.mapLayer(outputs["OUT_DEMAND"])
        self.assertIsNotNone(output)
        self.check_style(output)
        model=QgsLayerTreeModel(project.layerTreeRoot())
        node=project.layerTreeRoot().findLayer(output.id())
        self.assertGreater(len(model.layerLegendNodes(node)),len(output.renderer().ranges()))
        project.removeAllMapLayers()

    def test_saved_output_postprocessor(self):
        import tempfile
        from pathlib import Path
        from processing.gui.Postprocessing import handleAlgorithmResults
        project=QgsProject.instance()
        supply=layer("s",[("a",30,150000,170000)])
        demand=layer("d",[("a",10,150000,170000),("b",20,151000,170000)])
        with tempfile.TemporaryDirectory() as temp:
            path=str(Path(temp)/"demand.gpkg")
            context=QgsProcessingContext()
            context.setProject(project)
            feedback=QgsProcessingFeedback()
            alg=app.processingRegistry().createAlgorithmById("igeat_ulb:allocation")
            params={"SUPPLY":supply,"DEMAND":demand,"SUPPLY_FIELD":"w","DEMAND_FIELD":"w",
                    "OUT_DEMAND":QgsProcessingOutputLayerDefinition(path,project),
                    "OUT_SUPPLY":"memory:"}
            outputs,ok=alg.run(params,context,feedback)
            self.assertTrue(ok)
            self.assertTrue(Path(path).exists())
            handleAlgorithmResults(alg,context,feedback,params)
            output=next(l for l in project.mapLayers().values() if path in l.source())
            self.check_style(output)
            project.removeAllMapLayers()

    def test_collision_and_equal_distances(self):
        from qgis.core import QgsField
        from qgis.PyQt.QtCore import QVariant
        supply=layer("s",[("a",30,150000,170000)])
        demand=layer("d",[("a",10,150000,170000),("b",20,150000,170000),("zero",0,150000,170000)])
        demand.dataProvider().addAttributes([QgsField("gr_target",QVariant.Double),QgsField("gr_mean_m",QVariant.Double)])
        demand.updateFields()
        outputs=processing.run("igeat_ulb:allocation",{"SUPPLY":supply,"DEMAND":demand,
            "SUPPLY_FIELD":"w","DEMAND_FIELD":"w","OUT_DEMAND":"memory:","OUT_SUPPLY":"memory:"})
        o=outputs["OUT_DEMAND"]
        self.check_style(o,weight="gr_target1",distance="gr_mean_m1")
        self.assertEqual(len(o.renderer().ranges()),1)
        self.assertNotIn("OUT_FLOWS", outputs)
        outputs=processing.run("igeat_ulb:allocation",{
            "SUPPLY":supply,"DEMAND":demand,"SUPPLY_FIELD":"w","DEMAND_FIELD":"w",
            "OUT_DEMAND":"memory:","OUT_SUPPLY":"memory:","OUT_FLOWS":None})
        self.assertNotIn("OUT_FLOWS",outputs)


    def test_original_examples(self):
        from igeat_ulb.examples import load_examples, example_parameters, existing_examples
        project=QgsProject.instance()
        layers=load_examples(project)
        self.assertEqual(layers["supply"].featureCount(),824)
        self.assertEqual(layers["demand"].featureCount(),699)
        self.assertEqual(layers["ratio_map"].featureCount(),724)
        self.assertEqual(len(existing_examples(project)),3)
        self.assertEqual(load_examples(project)["supply"].id(),layers["supply"].id())
        self.assertEqual(len({f["example_id"] for f in layers["supply"].getFeatures()}),824)
        self.assertEqual(len({f["id"] for f in layers["supply"].getFeatures()}),631)
        params=example_parameters(layers)
        context=QgsProcessingContext()
        context.setProject(project)
        feedback=QgsProcessingFeedback()
        outputs=processing.run("igeat_ulb:allocation",dict(params, OUT_DEMAND="memory:",OUT_SUPPLY="memory:",
                                    OUT_FLOWS=QgsProcessing.TEMPORARY_OUTPUT),
                               context=context,feedback=feedback)
        self.assertEqual(outputs["OUT_DEMAND"].featureCount(),699)
        self.assertEqual(outputs["OUT_SUPPLY"].featureCount(),824)
        self.assertEqual(outputs["OUT_FLOWS"].featureCount(),824*699)
        self.assertFalse(outputs["OUT_FLOWS"].isSpatial())
        self.assertEqual(outputs["OUT_FLOWS"].providerType(),"memory")
        self.assertAlmostEqual(outputs["SUPPLY_TOTAL"],47896.28,places=7)
        self.assertAlmostEqual(outputs["DEMAND_TOTAL"],47896.28,places=7)
        self.assertEqual(outputs["CONVERGED"],"oui")
        self.check_style(outputs["OUT_DEMAND"])
        self.check_supply_style(outputs["OUT_SUPPLY"])
        print("ORIGINAL DATA:", {k:v for k,v in outputs.items() if not k.startswith("OUT_")})
        project.removeAllMapLayers()

    def test_invalid_crs(self):
        supply=layer("s", [("a",1,150000,170000)])
        demand=layer("d", [("b",1,150000,170000)])
        with self.assertRaises(QgsProcessingException):
            processing.run("igeat_ulb:allocation",{"SUPPLY":supply,"DEMAND":demand,
                "SUPPLY_FIELD":"w","DEMAND_FIELD":"w","CRS":"EPSG:4326",
                "OUT_DEMAND":"memory:","OUT_SUPPLY":"memory:"})


if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Integration)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    app.processingRegistry().removeProvider(provider)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0 if result.wasSuccessful() else 1)
