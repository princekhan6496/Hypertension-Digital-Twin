"""Import an authorized, user-supplied normalized IFCT 2017 CSV.

The official IFCT book states that electronic storage/reproduction for creating
products requires prior written permission. This importer does not download,
scrape, bundle, or redistribute the official tables. Import only a file you are
authorized to use and preserve the original food code and source page in notes.

Required columns: food_name, category, serving_g, protein_g, carbs_g, fat_g,
fiber_g, sodium_mg, potassium_mg, and one of energy_kcal or energy_kj.
All base values must be for 100 g edible portion (serving_g must be 100).
Optional nutrient columns (per 100 g): calcium_mg, iron_mg, zinc_mg,
magnesium_mg, phosphorus_mg, vitamin_c_mg, thiamin_mg, riboflavin_mg,
niacin_mg, folate_ug, food_code, regions, preparation.
"""
import argparse, csv
from app.core.database import SessionLocal
from app.models.entities import Food, FoodNutrient

REQUIRED = {'food_name','category','serving_g','protein_g','carbs_g','fat_g','fiber_g','sodium_mg','potassium_mg'}
OPTIONAL_NUTRIENTS = {
    'calcium_mg':('calcium','mg'),'iron_mg':('iron','mg'),'zinc_mg':('zinc','mg'),
    'magnesium_mg':('magnesium','mg'),'phosphorus_mg':('phosphorus','mg'),
    'vitamin_c_mg':('vitamin_c','mg'),'thiamin_mg':('thiamin','mg'),
    'riboflavin_mg':('riboflavin','mg'),'niacin_mg':('niacin','mg'),'folate_ug':('folate','µg'),
}

def number(row,key,default=None):
    raw=(row.get(key) or '').strip()
    if not raw: return default
    value=float(raw)
    if value < 0: raise ValueError(f'{key} cannot be negative')
    return value

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('csv_path'); ap.add_argument('--confirm-authorized-use',action='store_true',help='Confirm you have written permission to electronically store/use this IFCT-derived data in this product'); args=ap.parse_args()
    if not args.confirm_authorized_use: raise SystemExit('The official IFCT publication restricts electronic product use without prior written permission. Obtain permission and pass --confirm-authorized-use.')
    db=SessionLocal(); count=0
    try:
        with open(args.csv_path,newline='',encoding='utf-8-sig') as f:
            reader=csv.DictReader(f); headers=set(reader.fieldnames or [])
            missing=REQUIRED-headers
            if missing: raise SystemExit('Missing columns: '+', '.join(sorted(missing)))
            if not ({'energy_kcal','energy_kj'} & headers): raise SystemExit('Provide energy_kcal or energy_kj; IFCT energy tables commonly express energy in kJ.')
            for line,row in enumerate(reader, start=2):
                name=(row.get('food_name') or '').strip()
                if not name: continue
                try:
                    serving=number(row,'serving_g')
                    if serving != 100: raise ValueError('serving_g must be 100 for normalized IFCT import')
                    kcal=number(row,'energy_kcal')
                    if kcal is None: kcal=number(row,'energy_kj')/4.184
                    vals={k:number(row,k,0) for k in ['protein_g','carbs_g','fat_g','fiber_g','sodium_mg']}
                    potassium=number(row,'potassium_mg')
                except Exception as exc: raise ValueError(f'CSV line {line}: {exc}') from exc
                food=db.query(Food).filter(Food.name==name).first()
                if not food: food=Food(name=name,serving_g=100); db.add(food); db.flush()
                food.category=(row.get('category') or 'IFCT food').strip(); food.serving_g=100
                food.calories=kcal; food.protein=vals['protein_g']; food.carbs=vals['carbs_g']; food.fat=vals['fat_g']; food.fiber=vals['fiber_g']; food.sodium_mg=vals['sodium_mg']; food.potassium_mg=potassium
                food.preparation=(row.get('preparation') or 'as specified in imported source').strip()
                food_code=(row.get('food_code') or '').strip(); regions=(row.get('regions') or '').strip()
                food.source=('ICMR-NIN IFCT 2017; authorized CSV; per 100 g' + (f'; code {food_code}' if food_code else '') + (f'; regions {regions}' if regions else ''))[:160]
                food.quality='ifct2017_imported'
                for col,(nutrient,unit) in OPTIONAL_NUTRIENTS.items():
                    amount=number(row,col)
                    if amount is None: continue
                    entry=db.query(FoodNutrient).filter_by(food_id=food.id,nutrient=nutrient).first()
                    if not entry: entry=FoodNutrient(food_id=food.id,nutrient=nutrient,amount=amount,unit=unit); db.add(entry)
                    else: entry.amount=amount; entry.unit=unit
                count+=1
        db.commit(); print(f'Imported {count} authorized IFCT food rows. Verify food-code/region mapping and source page before clinical use.')
    except Exception:
        db.rollback(); raise
    finally: db.close()
if __name__=='__main__': main()
