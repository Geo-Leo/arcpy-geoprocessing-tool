# This geocoding script tool takes a table (xls, xlsx, or csv file) with an address field as 
# input and outputs a shapefile of the locations

import arcpy, csv, os, geopy
import pandas as pd
arcpy.env.overwriteOutput = True

# Add start message
arcpy.AddMessage("Started geocoding tool...")

# Get parameters for scipt tool
input_data = arcpy.GetParameterAsText(0)
address = arcpy.GetParameterAsText(1)
city = arcpy.GetParameterAsText(2)
state = arcpy.GetParameterAsText(3)
target_folder = arcpy.GetParameterAsText(4)
arcpy.env.workspace = target_folder
output_table_bool = arcpy.GetParameter(5)

# Set initial values for Excel and csv conversion booleans
excel_bool = False
csv_bool = False

# Return error if input is shapefile or a GDB feature class 
if input_data.endswith(".shp") or ".gdb\\" in input_data:
    arcpy.AddError("Table must be an Excel or csv file.")
    raise Exception

try:
    # Convert csv file to xlsx file to input into Excel to Table tool
    if input_data.endswith(".csv"):
        # Csv boolean to clean up intermediate data
        csv_bool = True
        # Read csv file and convert to xlsx
        input_data_csv = pd.read_csv(input_data)
        csv_to_excel = arcpy.env.workspace + "\\csv_to_excel.xlsx"
        input_data_csv.to_excel (csv_to_excel, index = None, header=True)
        # Create parameters for Excel To Table tool
        worksheet = ""
        data_xlsx = csv_to_excel
    else: # When input data is already an Excel file
        # Create parameters for Excel To Table tool
        worksheet = os.path.basename(input_data)
        worksheet = worksheet.replace("$", "")
        input_data = input_data.replace("\\" + worksheet + "$", "")
        data_xlsx = input_data

    # Convert input Excel file to csv to parse address field
    if input_data.endswith(".xlsx") or input_data.endswith(".xls"):
        # Excel boolean to clean up intermediate data
        excel_bool = True
        data_xls = pd.read_excel(input_data, worksheet, index_col=0)
        data_xls.to_csv('excel_to_csv.csv', encoding='utf-8')
        excel_to_csv = arcpy.env.workspace + "\\excel_to_csv.csv"
        split_address = arcpy.env.workspace + "\\split_address.csv"
        # Input for Split Address Into Components tool must be a csv file
        arcpy.geocoding.SplitAddressIntoComponents("USA", excel_to_csv, address, split_address)
    else: # When input data is already a csv file
        split_address = arcpy.env.workspace + "\\split_address.csv"
        # Run Split Address Into Components tool
        arcpy.geocoding.SplitAddressIntoComponents("USA", input_data, address, split_address)

    # Create empty address dictionary
    address_dict = {}
    # Read split addresses csv file
    with open(split_address, "r") as file:
        # Set up csv reader and process the header
        csv_reader = csv.reader(file)
        header = next(csv_reader)
        # Determine index number for address components and omit unit numbers 
        add_index1 = header.index("AddNum")
        add_index2 = header.index("StPreDir")
        add_index3 = header.index("StPreType")
        add_index4 = header.index("StName")
        add_index5 = header.index("StType")
        add_index6 = header.index("StDir")
        # Initialize index variable
        index = 0
        # Loop through each row in csv reader object
        for row in csv_reader:
            # Join address components into a single string
            new_address = [ row[add_index1], row[add_index2], row[add_index3], row[add_index4], row[add_index5], row[add_index6] ]
            addr_str = " ".join(new_address)
            # Add items to address dictionary using index as keys
            address_dict[index] = addr_str.strip()
            index += 1

    # Create scratch GDB table and run Excel To Table tool
    scratch_table = arcpy.env.scratchGDB + "\\Data_table"
    table = arcpy.conversion.ExcelToTable(Input_Excel_File=data_xlsx, Output_Table=scratch_table, Sheet=worksheet, field_names_row=1, cell_range="")

    # Add longitude and latitude fields to table; arcpy only allows mullable fields for GDB tables
    arcpy.management.AddField(in_table=table, field_name="long", field_type="FLOAT", field_precision=None, field_scale=15, field_is_nullable="NULLABLE")
    arcpy.management.AddField(in_table=table, field_name="lat", field_type="FLOAT", field_precision=None, field_scale=15, field_is_nullable="NULLABLE")

    # Nominatim geocoder for OpenStreetMap data
    from geopy.geocoders import Nominatim
    geolocator = Nominatim(timeout=10, user_agent="my_application")

    # If/esle statement to create tuple for input into UpdateCursor method
    if state == "": # If optional state field is left blank
        if city == "": # If optional city field is left blank
            in_tuple = (address, "long", "lat")
            addr_parameters = 1
        else:
            in_tuple = (address, city, "long", "lat")
            addr_parameters = 2
    else: # Optional state field is defined
        if city == "": # If optional city field is left blank
            in_tuple = (address, state, "long", "lat")
            addr_parameters = 2
        else:
            in_tuple = (address, city, state, "long", "lat")
            addr_parameters = 3

    # Initialize variables to keep count of geocoded, null, and processed features    
    geocode_count = 0
    null_count = 0
    count = 0
    
    # Update features in table for longitude and latitude fields
    with arcpy.da.UpdateCursor(table, in_tuple) as cursor:
        for row in cursor:
            # Create full address variable using address dictionary
            if addr_parameters == 3:
                full_address = address_dict[count] + ", " + row[1].strip() + ", " + row[2].strip()
            elif addr_parameters == 2:
                full_address = address_dict[count] + ", " + row[1].strip()
            else:
                full_address = address_dict[count]
            # Create location object using geocode method        
            location = geolocator.geocode(full_address)
            # Try/except block to update longitude and latitude in table
            try:
                row[-2] = location.longitude
                row[-1] = location.latitude
                geocode_count += 1
            # If error occurs when geocoding address, update longitude and latitdue with Null values
            except:
                row[-2] = None
                row[-1] = None
                null_count += 1
            # Display progress messages after every 30 features
            count += 1
            if count % 30 == 0:
                arcpy.AddMessage("Progress: processed " + str(count) + " features.")
            cursor.updateRow(row)
    
    # Add report messages about number of geocoded/not-geocoded addresses
    if geocode_count > 1:
        arcpy.AddMessage("Geocoded " + str(geocode_count) + " addresses.")
    elif geocode_count == 1:
        arcpy.AddMessage("Geocoded " + str(geocode_count) + " address.")
    if null_count > 1:
        arcpy.AddMessage("Could not geocode " + str(null_count) + " addresses.")
    elif null_count == 1:
        arcpy.AddMessage("Could not geocode " + str(null_count) + " address.")
    
    # Create basename from original input data
    basename = os.path.splitext(os.path.basename(input_data))[0]

    # Run XY Table To Point tool
    output_shp = arcpy.env.workspace + "\\" + basename + "_geocode.shp"
    arcpy.management.XYTableToPoint(in_table=table, out_feature_class=output_shp, x_field="long", y_field="lat", z_field="", 
                                    coordinate_system="GEOGCS[\"GCS_WGS_1984\",DATUM[\"D_WGS_1984\",SPHEROID[\"WGS_1984\",6378137.0,298.257223563]],PRIMEM[\"Greenwich\",0.0],UNIT[\"Degree\",0.0174532925199433]];-400 -400 1000000000;-100000 10000;-100000 10000;8.98315284119521E-09;0.001;0.001;IsHighPrecision")

    # Export Excel table if option is checked when running script tool
    if output_table_bool:
        # Run Table To Excel tool 
        output_xlsx = arcpy.env.workspace + "\\" + basename + "_geocode.xlsx"
        arcpy.conversion.TableToExcel(Input_Table=table, Output_Excel_File=output_xlsx, Use_field_alias_as_column_header="NAME", Use_domain_and_subtype_description="CODE")

    # Add completed message
    arcpy.AddMessage("Successfully completed geocoding tool!")

# Report if there was an error
except:
    arcpy.AddError("Could not complete geocoding tool.")
    print(arcpy.GetMessages())

else:
    # Add shapefile to current map
    try:
        project = arcpy.mp.ArcGISProject("CURRENT")
        map_frame = project.listMaps("Map")[0]
        map_frame.addDataFromPath(output_shp)
    except:
        arcpy.AddMessage("Could not add shapefile to current map.")

finally:
    # Remove intermediate data and delete cursor
    if csv_bool:
        arcpy.Delete_management(csv_to_excel) 
    if excel_bool:
        arcpy.Delete_management(excel_to_csv)
    arcpy.Delete_management(scratch_table)
    arcpy.Delete_management(arcpy.env.scratchGDB)
    arcpy.Delete_management(split_address)
    del cursor