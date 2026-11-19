from app.core.database import Base, engine, SessionLocal
from app.models.entities import Food, ModelVersion
Base.metadata.create_all(engine)
FOODS = [
("Poha with peas","grain",100,180,4,29,5,2.5,350,110,"estimated",True),
("Idli","grain",100,130,4,28,0.5,1.5,300,45,"estimated",True),
("Plain dosa","grain",100,168,4,28,4,1.2,320,80,"estimated",True),
("Roti whole wheat","grain",40,120,3.5,20,2,3,120,90,"estimated",True),
("Cooked brown rice","grain",100,123,2.7,25.6,1,1.8,5,43,"estimated",True),
("Cooked white rice","grain",100,130,2.7,28,0.3,0.4,2,35,"estimated",True),
("Moong dal cooked","pulse",100,105,7,19,0.4,7.6,230,266,"estimated",True),
("Chana cooked","pulse",100,164,8.9,27,2.6,7.6,240,291,"estimated",True),
("Rajma cooked","pulse",100,127,8.7,22.8,0.5,6.4,230,405,"estimated",True),
("Palak cooked","vegetable",100,23,3,3.8,0.3,2.4,70,466,"estimated",True),
("Lauki cooked","vegetable",100,15,0.6,3.7,0.1,1.2,2,150,"estimated",True),
("Carrot raw","vegetable",100,41,0.9,9.6,0.2,2.8,69,320,"estimated",True),
("Cucumber","vegetable",100,15,0.7,3.6,0.1,0.5,2,147,"estimated",True),
("Apple","fruit",100,52,0.3,13.8,0.2,2.4,1,107,"estimated",True),
("Guava","fruit",100,68,2.6,14.3,1,5.4,2,417,"estimated",True),
("Banana","fruit",100,89,1.1,22.8,0.3,2.6,1,358,"estimated",True),
("Plain curd","dairy",100,61,3.5,4.7,3.3,0,46,155,"estimated",True),
("Milk toned","dairy",100,58,3.1,4.8,3,0,50,150,"estimated",True),
("Roasted chana","snack",30,120,6,18,2,5,150,220,"estimated",True),
("Unsalted peanuts","snack",30,170,7,5,14,2.5,5,210,"estimated",True),
("Boiled egg","protein",50,78,6.3,0.6,5.3,0,62,63,"estimated",False),
("Grilled chicken","protein",100,165,31,0,3.6,0,74,256,"estimated",False),
]
def run():
    db=SessionLocal()
    try:
        if db.query(Food).count()==0:
            for name,cat,serv,cal,pro,carb,fat,fiber,sod,pot,quality,veg in FOODS:
                db.add(Food(name=name,category=cat,serving_g=serv,calories=cal,protein=pro,carbs=carb,fat=fat,fiber=fiber,sodium_mg=sod,potassium_mg=pot,source="Illustrative seed estimate; replace/verify against ICMR-NIN IFCT",quality=quality,vegetarian=veg))
        if not db.query(ModelVersion).filter_by(name="weight-scenario").first():
            db.add(ModelVersion(name="weight-scenario",version="1.0.0",status="scenario_only",metrics={},notes="Transparent energy-balance scenario, not clinically validated."))
        db.commit(); print(f"Seed complete: {db.query(Food).count()} foods")
    finally: db.close()
if __name__=="__main__": run()
